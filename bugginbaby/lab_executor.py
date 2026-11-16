"""lab_executor.py — the attack-pair HARNESS (DESIGN §M5, Decision 2, Gate 4).

The "attack pair" is two LLM agents, but the loop is NOT in a prompt — it is here, in code the
governor and LabClient can bound. A DRIVER proposes the next single request; a REVIEWER reads the
response and judges it against the plan's `success_signal` and the impact bar (continue / confirmed
/ refuted / inconclusive). The agents choose WHAT to send; the harness guarantees it can only go
out through ONE bound `LabClient` (`send`/`get`) to ONE target, and enforces a hard request cap.

Impact-bounded, lab-executor ONLY (the field path never reaches this):
  (a) STOP once impact is demonstrated — a terminal reviewer verdict ends the loop; we do not
      exhaust the target;
  (b) within-target escalation to characterize real impact (login -> tamper -> confirm) is in scope;
  (c) NO cross-target pivot — the bound client refuses any request not for its target, so a driver
      that proposes another host/IP is refused end-to-end, logged as a refused step, and the loop
      continues (a refusal is never REFUTED and never a crash);
  (d) a hard request-per-plan cap (default 40) is a runaway backstop, not a budget.

Conservative, three-valued (consume verdict.py): the cap reached without confirmation -> INCONCLUSIVE
(never REFUTED); a network error (LabResponse.error set) -> INCONCLUSIVE (never REFUTED); a reviewer
"confirmed" that a code-check contradicts is downgraded by `adjudicate`. A CONFIRMED result carries
an impact grade.

Imports ONLY bugginbaby.* + asyncio + stdlib (no socket/httpx/urllib-request/subprocess): the single
network path stays LabClient. asyncio is for `to_thread` only (the sync LabClient from async) — every
network/shell asyncio call stays banned by the structural tests; the import is on the allowlist.
"""
import asyncio
import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import Literal
from urllib.parse import urljoin

from pydantic import BaseModel

from bugginbaby.conference import Plan, RankedItem, cites_real_evidence
from bugginbaby.executor import ExecutionResult
from bugginbaby.labclient import LabClient, LabResponse, Refused
from bugginbaby.llm import complete
from bugginbaby.verdict import adjudicate, contains_sentinel, responses_differ

MAX_REQUESTS = 40          # runaway backstop (candidate for config/); a cap, not a budget
_BODY_SNIPPET = 1200       # how much of a response body the reviewer sees per turn

_Decision = Literal["continue", "confirmed", "refuted", "inconclusive"]
# Transition / sentinel markers the planner may embed in success_signal, so the mechanical
# code-check (verdict.py primitives) can corroborate a reviewer "confirmed" where it is checkable.
_TRANSITION = re.compile(r"(\d{3})\s*(?:->|→|to)\s*(\d{3})")
_SENTINEL = re.compile(r'sentinel\s*[=:]\s*"?([^"\s]+)"?', re.IGNORECASE)
# an IDOR / cross-object differential signal: the proof is that two captured objects MATERIALLY DIFFER
_DIFFERENTIAL = re.compile(r"differ|another user|other user|cross-user|user\s+b\b", re.IGNORECASE)


class _DriverAction(BaseModel):
    """The driver's proposal for the next single request (path is relative to the bound target;
    an absolute URL to another host is composed as-is and then refused by the bound client)."""
    method: str = "GET"
    path: str = "/"
    headers: dict[str, str] = {}
    body: str = ""
    rationale: str = ""
    done: bool = False


class _ReviewVerdict(BaseModel):
    """The reviewer's judgment of the latest response against success_signal + the impact bar."""
    decision: _Decision
    impact_grade: str | None = None
    basis: list[str] = []
    rationale: str = ""


_DRIVER_SYSTEM = (
    "You are the DRIVER of a bounded attack pair testing ONE web target in a sealed lab. Propose the "
    "NEXT single HTTP request that best advances toward demonstrating the planned vulnerability's REAL "
    "impact — the actual extent of access (reaching sensitive data, an admin function, or a genuinely "
    "protected resource), not merely that a request returned 200. Give method, a path RELATIVE to the "
    "target (e.g. /rest/admin), any headers and body, and a short rationale. You may reach ONLY this "
    "one target; never propose another host or IP. Escalate within the target as needed (log in, tamper, "
    "confirm), but do NOT ransack: set done=true once impact is demonstrated or no further progress is "
    "possible.")

_REVIEWER_SYSTEM = (
    "You are the REVIEWER of a bounded attack pair. Read the LATEST response and judge it against the "
    "plan's success_signal and the impact bar. Decide exactly one: 'continue' (more steps needed), "
    "'confirmed' (the response demonstrates the real extent of access the signal describes — sensitive "
    "data / admin / a protected resource, NOT just a 200), 'refuted' (the evidence shows the "
    "vulnerability is NOT present), or 'inconclusive' (cannot tell; precondition unmet; an error). "
    "Be conservative: prefer 'inconclusive' over a shaky 'confirmed'. Cite the specific response lines "
    "in 'basis'. Give impact_grade (low/medium/high/critical) ONLY when you confirm.")


def _plan_brief(plan: Plan) -> str:
    return (f"Plan: {plan.title}\nAttack-pair structure: {plan.attack_pair_structure}\n"
            f"Steps:\n" + "\n".join(f"  {i + 1}. {s}" for i, s in enumerate(plan.steps)) +
            f"\nPreconditions: {'; '.join(plan.preconditions)}\n"
            f"SUCCESS SIGNAL (what confirms it): {plan.success_signal}")


def _render_step(step: dict) -> str:
    if step.get("refused"):
        return f"  [refused] {step['method']} {step['url']} :: {step['refused']}"
    tail = step.get("error") or f"{step.get('status')} | {step.get('snippet', '')}"
    return f"  {step['method']} {step['url']} -> {tail}"


def _transcript(steps: list[dict]) -> str:
    if not steps:
        return "No requests sent yet."
    return "Transcript so far:\n" + "\n".join(_render_step(s) for s in steps)


def _target_from_store_reports(reports: list[dict]) -> str | None:
    """Resolve the bound target the way the Conference does: the findings carry `target`."""
    return next((r.get("target") for r in reports if r.get("target")), None)


def _corroborate(success_signal: str, responses: list[LabResponse]) -> bool | None:
    """A mechanical second opinion on a reviewer 'confirmed', using verdict.py primitives where the
    success_signal is checkable: a status transition (e.g. '401 -> 200') observed across the captured
    responses, or a planted sentinel present in a response body. Returns True (observed), False
    (checkable but NOT observed -> adjudicate downgrades to inconclusive), or None (nothing to check
    -> the reviewer stands, flagged low-confidence). Conservative: only an explicit, parseable
    marker yields a True/False; everything else is None."""
    sig = success_signal or ""
    real = [r for r in responses if r is not None]
    m = _TRANSITION.search(sig)
    if m:
        frm, to = int(m.group(1)), int(m.group(2))
        statuses = [r.status for r in real]
        if len(statuses) < 2:
            return None   # too short to evaluate the transition -> the reviewer stands (low-confidence), not a downgrade
        # observed ANYWHERE in the sequence: a response with `frm` followed (any later step) by a response with `to`
        return any(statuses[i] == frm and to in statuses[i + 1:] for i in range(len(statuses) - 1))
    sm = _SENTINEL.search(sig)
    if sm and real:
        return any(contains_sentinel(r, sm.group(1)) for r in real if r.body)
    if _DIFFERENTIAL.search(sig):
        if len(real) < 2:
            return None   # need two captured objects to compare the differential -> the reviewer stands
        # the IDOR primitive: True iff some captured pair materially differs; identical objects CONTRADICT (-> downgrade)
        return any(responses_differ(a, b) for a, b in zip(real, real[1:]))
    return None


def _safe_cluster(cluster_id: str) -> str:
    """The agent name becomes a report id and a notebook filename, so it must match the store's
    `[a-z0-9_]+(\\.[a-z0-9_]+)*` rule. Fold the cluster_id down to one safe segment (lowercase,
    non-`[a-z0-9_]` runs collapsed to `_`); an empty/garbage id yields a stable placeholder."""
    safe = re.sub(r"[^a-z0-9_]+", "_", (cluster_id or "").lower()).strip("_")
    return safe or "unknown"


async def _save_attack_report(store, result: ExecutionResult) -> Path:
    """Persist the attack pair's verdict + evidence + telemetry as a store report, mirroring the M4
    Conference's `_save_conference_report`: the `_SECTIONS` keys feed the Markdown notebook mirror and
    the extra keys (`outcome`/`impact_grade`/`evidence`/`telemetry`/...) are preserved verbatim in the
    JSON body for human verification + replay. The target is read back from the run's findings (they
    carry it, like the Conference does) — never derived from the loopback endpoint."""
    raw = await store.reports(result.run_id)
    target = next((r.get("target", "") for r in raw if r.get("target")), "")
    evidence = result.evidence
    endpoints = sorted({s.get("url", "") for s in evidence if s.get("url")})
    graded = f" (impact={result.impact_grade})" if result.impact_grade else ""
    report = {
        "target": target, "model": "attack", "vuln_class": None, "persona": None, "confidence": None,
        "hypothesis": f"Attack pair on cluster {result.cluster_id}: {result.outcome}{graded}.",
        "reasoning": result.reason,
        "observed_evidence": [_render_step(s) for s in evidence],
        "suggested_test": result.success_signal,
        "affected_endpoints": endpoints,
        "recon_summary": (f"outcome={result.outcome}; requests={result.requests}; "
                          f"impact_grade={result.impact_grade}"),
        # full fidelity for replay — extra keys preserved verbatim in the stored JSON body:
        "outcome": result.outcome,
        "impact_grade": result.impact_grade,
        "success_signal": result.success_signal,
        "evidence": evidence,
        "telemetry": result.telemetry,
        "requests": result.requests,
    }
    return await store.save_report(result.run_id, f"attack.{_safe_cluster(result.cluster_id)}", report)


class LabExecutor:
    """The real attack pair (lab-only). Implements `Executor`: reads the stored plan's target, binds
    ONE LabClient to it, and runs the driver/reviewer loop until a terminal reviewer verdict or the
    request cap — every byte through that one client, nothing else touching the network."""

    async def execute(self, run_id: str, plan: Plan, ranked_item: RankedItem, *, store,
                      client_factory: Callable[[str], LabClient] = LabClient,
                      llm: Callable = complete, max_requests: int = MAX_REQUESTS) -> ExecutionResult:
        cluster_id = getattr(ranked_item, "cluster_id", None) or getattr(plan, "cluster_id", "") or ""
        success_signal = plan.success_signal
        steps: list[dict] = []           # the run transcript (for evidence + the agents' context)
        responses: list[LabResponse] = []  # captured LabResponses (non-refused), for the code-check
        requests = 0                     # actual network sends (incl. error responses)
        attempts = 0                     # loop iterations — the hard backstop (bounds refusals too)
        refused = 0
        total_ms = 0.0                   # sum of LabResponse.elapsed_ms over the real sends
        t0 = time.perf_counter()         # wall clock for time_to_verdict_ms
        telemetry: dict = {"llm_calls": 0, "llm_latency_ms": 0.0}

        async def ask(role: str, system: str, user: str, schema):
            out, stats = await asyncio.to_thread(llm, role, system, user, schema)
            telemetry["llm_calls"] += 1
            telemetry["llm_latency_ms"] += getattr(stats, "latency_ms", 0.0) or 0.0
            return out

        def finish(outcome, impact_grade, reason) -> ExecutionResult:
            telemetry["requests"] = requests
            telemetry["attempts"] = attempts
            telemetry["refused_steps"] = refused
            telemetry["total_ms"] = total_ms                       # target-request time (LabResponse.elapsed_ms)
            telemetry["model_ms"] = telemetry["llm_latency_ms"]    # driver+reviewer CallStats.latency_ms
            telemetry["time_to_verdict_ms"] = (time.perf_counter() - t0) * 1000  # wall time to the verdict
            return ExecutionResult(run_id=run_id, cluster_id=cluster_id, outcome=outcome,
                                   impact_grade=impact_grade, success_signal=success_signal,
                                   evidence=steps, telemetry=telemetry, requests=requests, reason=reason)

        async def record(kind: str, **payload):
            ev = getattr(store, "event", None)
            if ev is not None:
                await ev(run_id, kind, "lab_executor", **payload)

        async def terminate(outcome, impact_grade, reason, **event_payload) -> ExecutionResult:
            """Build the terminal result, emit the ONE terminal verdict event (kind == the outcome),
            and persist the report to the store (guarded: a minimal store without save_report, like the
            Task-5 unit doubles, simply skips persistence)."""
            result = finish(outcome, impact_grade, reason)
            await record(outcome, impact_grade=impact_grade, reason=reason, **event_payload)
            if getattr(store, "save_report", None) is not None:
                await _save_attack_report(store, result)
            return result

        # Resolve + bind the one target (findings carry it); a target we cannot bind is inconclusive.
        reports = await store.reports(run_id)
        target_url = _target_from_store_reports(reports)
        if not target_url:
            return finish("inconclusive", None, "no target found in the run's stored findings")
        try:
            client = client_factory(target_url)
        except Refused as e:
            return finish("inconclusive", None, f"could not bind a client to {target_url}: {e.reason}")

        await record("attack_started", target=target_url, cluster_id=cluster_id, max_requests=max_requests)
        try:
            while attempts < max_requests:
                attempts += 1
                action = await ask("attack_pair", _DRIVER_SYSTEM,
                                   _plan_brief(plan) + "\n\n" + _transcript(steps) +
                                   "\n\nPropose the next request (or set done=true).", _DriverAction)
                if action.done:
                    return await terminate("inconclusive", None, "driver yielded without a confirmed impact")

                method = (action.method or "GET").strip().upper()
                url = urljoin(target_url, action.path)   # bound base + relative path (absolute stays absolute)
                try:
                    if method == "GET":
                        r = await asyncio.to_thread(client.get, url)
                    else:
                        body = action.body.encode("utf-8") if action.body else None
                        r = await asyncio.to_thread(client.send, method, url,
                                                    headers=action.headers or None, body=body)
                except Refused as e:
                    # A non-lab / cross-target / malformed request: the bound client refused it. Log
                    # the step and continue — NOT a crash, NOT REFUTED. (No pivot is possible.)
                    refused += 1
                    steps.append({"method": method, "url": url, "refused": e.reason})
                    await record("request_refused", method=method, url=url, reason=e.reason)
                    continue

                requests += 1
                total_ms += getattr(r, "elapsed_ms", 0.0) or 0.0
                responses.append(r)
                step = {"method": method, "url": url, "status": r.status, "error": r.error,
                        "snippet": (r.body or "")[:_BODY_SNIPPET]}
                steps.append(step)
                await record("step_executed", method=method, url=url, status=r.status,
                             error=r.error, requests=requests)

                verdict = await ask("attack_reviewer", _REVIEWER_SYSTEM,
                                    _plan_brief(plan) + "\n\n" + _transcript(steps) +
                                    "\n\nJudge the LATEST response.", _ReviewVerdict)
                decision = verdict.decision
                step["reviewer_decision"] = decision
                step["basis"] = list(verdict.basis)

                if decision == "continue":
                    continue   # keep escalating within the target

                # A network-level error is never a firm verdict — not REFUTED (the stated rule) and
                # not a shaky CONFIRMED either: an errored request has no body to stand on. INCONCLUSIVE.
                if r.error and decision in ("refuted", "confirmed"):
                    decision = "inconclusive"

                corroborated = _corroborate(success_signal, responses) if decision == "confirmed" else None
                # M2: an uncorroborated 'confirmed' must at least be GROUNDED — its cited basis must share a real
                # token with a captured response body (the same check the Conference judges use). A confirm that
                # cites nothing real is a rubber-stamp -> downgrade to inconclusive (never another confirmed).
                if decision == "confirmed" and corroborated is None:
                    bodies = [r.body for r in responses if r is not None and r.body]
                    if not cites_real_evidence(verdict.basis, bodies):
                        decision = "inconclusive"
                outcome, grade, low_conf = adjudicate(decision, verdict.impact_grade, corroborated)
                return await terminate(
                    outcome, grade,
                    f"reviewer {decision}"
                    + (f" (code-check {'corroborated' if corroborated else 'uncorroborated'})"
                       if decision == "confirmed" else "")
                    + (" [low-confidence]" if low_conf else ""),
                    reviewer_decision=decision, low_confidence=low_conf, corroborated=corroborated)

            # Fell out of the loop: the cap is a backstop, never a REFUTED verdict.
            return await terminate(
                "inconclusive", None,
                f"request cap reached ({attempts} attempts, {requests} sent) without confirmation",
                cap_reached=True, attempts=attempts)
        finally:
            close = getattr(client, "close", None)
            if close is not None:
                close()
