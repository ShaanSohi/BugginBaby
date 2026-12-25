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

from pydantic import BaseModel, field_validator

from bugginbaby.conference import Plan, RankedItem, cites_real_evidence
from bugginbaby.executor import ExecutionResult
from bugginbaby.labclient import LabClient, LabResponse, Refused
from bugginbaby.llm import LLMError, complete
from bugginbaby.recon import shell_signature
from bugginbaby.verdict import adjudicate, contains_sentinel, responses_differ
from bugginbaby import precision   # #7 fix A: intended-public allowlist (stricter-only confirm-gate add-on)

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

    @field_validator("decision", mode="before")
    @classmethod
    def _normalize_decision(cls, v):
        """Fix B (2026-12-18): a 3B reviewer emits noisy decision tokens ('Confirmed.', ' CONFIRMED ',
        'inconcile', 'partially_confirmed') that used to fail the Literal -> LLMError -> D2(b) INCONCLUSIVE,
        crashing/aborting the attack over a formatting miss. Normalize case/surrounding-quotes/trailing-punct
        to the four canonical tokens; anything that does NOT match EXACTLY becomes 'continue' (re-judge on the
        next step) — NEVER 'confirmed'. Unparseable JSON still fails upstream in complete() -> LLMError -> D2(b).
        NOTE (verdict-path-adjacent): an exactly-canonical 'Confirmed' now reaches the bar instead of ending
        INCONCLUSIVE — reviewed line-by-line before merge. The bar (grounding + corroboration) is unchanged."""
        if not isinstance(v, str):
            return "continue"
        # strip surrounding quotes/whitespace from BOTH ends, but punctuation from the END only — a LEADING
        # '!'/'.' must survive so "!confirmed" (a negation) can never become "confirmed" (inversion-safe).
        s = v.strip().strip('\'"').strip().rstrip('.!,;: \t\r\n').lower()
        return s if s in {"continue", "confirmed", "refuted", "inconclusive"} else "continue"


_DRIVER_SYSTEM = (
    "You are the DRIVER of a bounded attack pair testing ONE web target in a sealed lab. You are given "
    "RECON GROUND TRUTH: the REAL endpoints and status codes recon actually observed. Attack THOSE real "
    "surfaces — NEVER invent an endpoint (a made-up path like /api/protected-resource just returns "
    "404/500 and wastes a request). Favor the surfaces recon saw return 200 WITHOUT auth (likely real "
    "exposure to read — e.g. a /ftp directory listing or a backup/config file); a recon 401/403 is an "
    "auth WALL, so do not keep re-hammering it unless you can first obtain a valid session. "
    "This target is a single-page app: it returns 200 + the app shell (index.html) for ANY unknown "
    "route, so a 200 is NOT proof a resource exists — a step the transcript marks [app shell] was a "
    "shell echo, not a real hit; do not chase such paths. Do NOT re-request a path you already tried "
    "(a step marked [skipped: already visited] was not sent) — spend each request on a NEW grounded "
    "surface from the recon ground truth above. "
    "Propose the NEXT single HTTP request that best advances toward "
    "demonstrating the planned vulnerability's REAL impact — the actual extent of access (reaching "
    "sensitive data, an admin function, or a genuinely protected resource), not merely that a request "
    "returned 200. Give method, a path RELATIVE to the target (e.g. /rest/admin), any headers and body, "
    "and a short rationale. You may reach ONLY this one target; never propose another host or IP. "
    "Escalate within the target as needed (log in, tamper, confirm), trying concrete, grounded "
    "approaches for the finding's vuln class — one per turn. Do NOT set done=true after a single probe: "
    "PERSIST across the observed surfaces and escalation steps, and set done=true ONLY once impact is "
    "demonstrated or you have genuinely run out of grounded approaches — deep, not pointlessly long. "
    "SWEEP THEN ESCALATE: first VISIT every recon-confirmed real-200 surface in the checklist below "
    "(breadth), THEN escalate on the richest (depth). A 401/403 is a WALL — after one probe, PIVOT to an "
    "UNVISITED real-200 instead of re-hammering the wall; a [denial] step is access ENFORCED, not a finding. "
    "The transcript tags each step [real 200] / [denial] / [app shell]; chase the real surfaces, not the walls.")

_REVIEWER_SYSTEM = (
    "You are the REVIEWER of a bounded attack pair. Read the LATEST response and judge it against the "
    "plan's success_signal and the impact bar. Decide exactly one: 'continue' (the attack is not done — "
    "more steps or other grounded approaches remain; PREFER THIS while the driver still has untried "
    "surfaces and budget remains — one uninformative response such as a 404/500/error is a reason to "
    "keep going, NOT to give up), 'confirmed' (the response demonstrates the real extent of access the "
    "signal describes — sensitive data / admin / a protected resource, NOT just a 200), 'refuted' (the "
    "evidence positively shows the vulnerability is NOT present), or 'inconclusive' (reserve this for "
    "GENUINE exhaustion — no grounded approach remains to try). Be conservative about confirming: prefer "
    "'inconclusive' over a shaky 'confirmed'. Cite the specific response lines in 'basis'. Give "
    "impact_grade (low/medium/high/critical) ONLY when you confirm.")


def _plan_brief(plan: Plan) -> str:
    return (f"Plan: {plan.title}\nAttack-pair structure: {plan.attack_pair_structure}\n"
            f"Steps:\n" + "\n".join(f"  {i + 1}. {s}" for i, s in enumerate(plan.steps)) +
            f"\nPreconditions: {'; '.join(plan.preconditions)}\n"
            f"SUCCESS SIGNAL (what confirms it): {plan.success_signal}")


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", (s or "").lower()).strip("_")


def _evidence_for_cluster(cluster_id: str, reports: list[dict]) -> tuple[list[str], list[str]]:
    """The REAL surfaces recon saw for the attacked cluster — (affected_endpoints, observed_evidence) —
    gathered from the ideator findings whose vuln_class matches `cluster_id` (a vuln_class slug, maybe
    with a `_N` disambiguation suffix). Falls back to ALL recon findings when none match, so the driver
    is ALWAYS grounded in real endpoints instead of inventing them. (The Conference report stores the
    ranked items + plans but not the clusters, so the findings themselves are the grounding source.)"""
    base = _slug(re.sub(r"_\d+$", "", cluster_id or ""))
    findings = [r for r in reports if r.get("vuln_class")]
    members = [r for r in findings if _slug(r["vuln_class"]) == base] or findings
    endpoints = list(dict.fromkeys(e for r in members for e in (r.get("affected_endpoints") or [])))
    evidence = list(dict.fromkeys(e for r in members for e in (r.get("observed_evidence") or [])))
    return endpoints, evidence


def _grounding_brief(endpoints: list[str], evidence: list[str], *, max_ev: int = 12) -> str:
    """The driver-facing RECON GROUND TRUTH block: the real endpoints + what recon observed."""
    if not endpoints and not evidence:
        return ""
    out = ["RECON GROUND TRUTH — attack ONLY these REAL, observed surfaces; do NOT invent endpoints:"]
    if endpoints:
        out.append("Observed endpoints:\n" + "\n".join(f"  - {e}" for e in endpoints))
    if evidence:
        out.append("What recon actually saw (endpoint + status):\n"
                   + "\n".join(f"  - {e}" for e in evidence[:max_ev]))
    return "\n".join(out)


_LEVER_PUBLIC = re.compile(r"(^/$|/products|/api/products|/rest/products|\.(js|css|png|jpe?g|svg|ico|woff2?|map)$)", re.I)


def _pathkey(url: str) -> str:
    return re.sub(r"^https?://[^/]+", "", url or "").split("?")[0].rstrip("/").lower() or "/"


def _real_200_surfaces(cluster_id: str, reports: list[dict]) -> list[str]:
    """Driver-lever (6_006): the recon-confirmed, non-public, non-shell real-200 PATHS for the cluster — the
    surfaces the driver should SWEEP before yielding. Parsed from recon evidence lines ('GET <path> -> 200 ...').
    Read-only steering input; never feeds the confirm bar."""
    _, evidence = _evidence_for_cluster(cluster_id, reports)
    out: list[str] = []
    for e in evidence:
        m = re.match(r"GET\s+(\S+)\s*->\s*200\b", e)
        if m and not _LEVER_PUBLIC.search(m.group(1)) and "shell" not in e.lower():
            k = _pathkey(m.group(1))
            if k not in out:
                out.append(k)
    return out


def _is_attack_worthy(item) -> bool:
    """A cluster is worth attacking unless the Conference floored it to support='no' (likelihood <= 0.15):
    attacking a finding the evidence already falsified just burns the shared budget."""
    return getattr(getattr(item, "judgment", None), "support", None) != "no"


async def attack_ranked_plans(run_id, ranked, plans, *, store, executor, total_budget: int = MAX_REQUESTS,
                              **execute_kwargs):
    """Thin orchestration over the UNCHANGED executor loop (Task 3): attack the attack-worthy
    (support != 'no') ranked clusters that have a plan, in ranked order, within ONE SHARED request
    budget, stopping at the FIRST genuine confirmed. Returns that confirmed result, or the last result
    attempted if none confirmed. Falls back to the single top-ranked plan when nothing is attack-worthy
    (the prior top-1 behavior), so a weak run still probes its best candidate."""
    ordered = sorted(ranked, key=lambda i: (-i.score, i.cluster_id))
    with_plan = [i for i in ordered if i.cluster_id in plans]
    candidates = [i for i in with_plan if _is_attack_worthy(i)] or with_plan[:1]
    remaining, last = total_budget, None
    for item in candidates:
        if remaining <= 0:
            break
        last = await executor.execute(run_id, plans[item.cluster_id], item, store=store,
                                      max_requests=remaining, **execute_kwargs)
        remaining -= getattr(last, "requests", 0) or 0
        if last.outcome == "confirmed":
            return last
    return last


def _render_step(step: dict) -> str:
    if step.get("refused"):
        return f"  [refused] {step['method']} {step['url']} :: {step['refused']}"
    if step.get("duplicate"):
        return f"  [skipped: already visited this attack — try a NEW surface] {step['method']} {step['url']}"
    tail = step.get("error") or f"{step.get('status')} | {step.get('snippet', '')}"
    if step.get("shell"):
        cls = " [app shell — the SPA returns this for ANY unknown route; NOT a real resource]"
    elif step.get("status") in (401, 403):
        cls = " [denial — access ENFORCED here, not a finding; pivot to a real surface]"
    elif step.get("status") == 200:
        cls = " [real 200]"
    else:
        cls = ""
    return f"  {step['method']} {step['url']} -> {tail}{cls}"


def _transcript(steps: list[dict]) -> str:
    if not steps:
        return "No requests sent yet."
    return "Transcript so far:\n" + "\n".join(_render_step(s) for s in steps)


def _target_from_store_reports(reports: list[dict]) -> str | None:
    """Resolve the bound target the way the Conference does: the findings carry `target`."""
    return next((r.get("target") for r in reports if r.get("target")), None)


def _root_shell_sig_from_reports(reports: list[dict]) -> tuple:
    """F2 (#2): the recon root app-shell signature (shell_signature of GET /, persisted by the ideator),
    used by the gate to exclude a single-path shell echo. JSON round-trips a tuple to a list, so rebuild
    the (title, (script_srcs,)) tuple; absent/malformed -> ("", ()) (no-op: pre-F2 behavior)."""
    for r in reports:
        rs = r.get("root_shell_sig")
        if rs:
            try:
                return (rs[0], tuple(rs[1]))
            except (IndexError, TypeError):
                return ("", ())
    return ("", ())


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
        # #12: ONLY a DENIED->SUCCESS flip (401/403 -> 2xx) corroborates an access/bypass claim. A benign
        # same-direction change -- 200->401 (auth re-enforced), 200->500 (server error) -- is NOT evidence of
        # access and must NOT stand as a corroboration; it falls through to the (unchanged) grounding gate.
        if not (frm in (401, 403) and 200 <= to < 300):
            return None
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


def _real_grounding_bodies(responses: list, sent_sigs: list[tuple[str, tuple]],
                           root_shell_sig: tuple = ("", ())) -> list[str]:
    """The grounding set handed to cites_real_evidence at the confirm gate, with SPA-shell echoes REMOVED.
    A shell is an HTML fingerprint (recon.shell_signature: <title> + <script src>) served at >=2 DISTINCT
    paths this attack — an SPA returns the same index.html for any unknown route, so such a body is not real
    evidence a resource exists (it caused the run-1 /etc/passwd false-confirm). Classified across ALL captured
    sends, so the FIRST shell occurrence is excluded too, not only a later repeat.

    Fix A (2026-12-18): ALSO excludes 401/403 DENIAL bodies. A response that was itself denied (auth
    enforced) is not evidence of access/exposure — grounding a "confirmed exposure" on a denial body is
    self-contradictory (FP-B, run 05bf82 /ftp/package.json.bak 403). This mirrors recon's honest_evidence,
    which already treats 401/403 as auth-enforced; here it propagates into the attack loop. ONLY 401/403 are
    dropped — a 5xx body (e.g. a stack trace / SQL error) can be genuine disclosure and must still ground.

    This filters only the gate's INPUT; the bar primitives (_corroborate / cites_real_evidence / adjudicate)
    are untouched. Stricter-only: it can only SHRINK the grounding set, so it can only ever turn a confirm
    INTO an inconclusive, never the reverse.

    F2 (2026-12-23, authorized, #2): `root_shell_sig` (recon's shell_signature of GET /, persisted and read
    at the gate) is ALSO excluded even when it appears at only ONE path this attack -- the >=2-path count
    detector below misses a single-path app-shell echo. Empty ("", ()) == the pre-F2 behavior (no-op); a
    known sig only GROWS `shells`, so this stays stricter-only."""
    paths_by_sig: dict[tuple, set[str]] = {}
    for url, sig in sent_sigs:
        if sig != ("", ()):
            paths_by_sig.setdefault(sig, set()).add(url)
    shells = {sig for sig, urls in paths_by_sig.items() if len(urls) >= 2}
    if root_shell_sig != ("", ()):          # F2 (#2): the KNOWN app shell is a shell even at ONE path
        shells.add(root_shell_sig)
    return [r.body for r, (url, sig) in zip(responses, sent_sigs)
            if r is not None and r.body and sig not in shells and r.status not in (401, 403)]


# 8_001 surface-scoped grounding — the approved confirm-bar change. Pure, self-contained; the bar primitives
# (_corroborate / cites_real_evidence / adjudicate / _normalize_decision) stay byte-identical — this only
# filters the gate's INPUT, like the SPA-shell/denial exclusion already inside _real_grounding_bodies.
_SIG_SURFACE = re.compile(r"/[\w./%-]+")


def _norm_path(url: str) -> str:
    """A URL or path -> its bare, lowercased path (scheme+host and query stripped). Matches the extraction the
    collide detector / FP-corpus builder uses, so the bar and the evidence agree on a surface."""
    return re.sub(r"^https?://[^/]+", "", url or "").split("?")[0].rstrip("/").lower() or "/"


def _signal_surfaces(success_signal: str) -> list[str]:
    """The surface(s) a success_signal NAMES — every url-path-like token, normalized, in text order (deduped).
    The FIRST is the collide detector's `named_surface`; scoping unions over all of them (a confirm may
    legitimately ground on any surface the signal names)."""
    out: list[str] = []
    for m in _SIG_SURFACE.findall(success_signal or ""):
        p = _norm_path(m)
        if p not in out:
            out.append(p)
    return out


def _scoped_grounding_bodies(success_signal: str, responses: list,
                             sent_sigs: list[tuple[str, tuple]],
                             root_shell_sig: tuple = ("", ())) -> list[str]:
    """`_real_grounding_bodies`, SCOPED to the surface(s) the success_signal names: keep only the real bodies
    whose request URL path matches a named surface (case-insensitive; union when several are named). Approved
    fallback -> empty set when the signal names no surface, or no kept body is on a named surface.

    STRICTER-ONLY: the result is a SUBSET of `_real_grounding_bodies(responses, sent_sigs)` (it only filters),
    so it can only ever turn a confirm INTO an inconclusive, never create one."""
    real = _real_grounding_bodies(responses, sent_sigs, root_shell_sig)
    surfaces = set(_signal_surfaces(success_signal))
    if not surfaces:
        return []
    on_surface = {r.body for r, (url, sig) in zip(responses, sent_sigs)
                  if r is not None and r.body
                  and any(_norm_path(url) == s or _norm_path(url).startswith(s + "/") for s in surfaces)}
    return [b for b in real if b in on_surface]


def _surface_emit(success_signal: str, responses: list, sent_sigs, root_shell_sig: tuple = ("", ())) -> dict:
    """9_005 EMIT-ONLY: the surfaces the signal NAMED vs the surfaces whose bodies actually GROUNDED
    (through the byte-identical scoped gate). Pure -- it CALLS the grounding primitives and decides
    NOTHING; it only feeds the gate's terminal event so the app can show named-vs-grounded (9_019) and
    why a confirm did not stand (9_020). A surface NAMED but absent from `grounded` is an ungrounded claim."""
    grounded_bodies = set(_scoped_grounding_bodies(success_signal, responses, sent_sigs, root_shell_sig))
    grounded: list[str] = []
    for r, (url, _sig) in zip(responses, sent_sigs):
        if r is not None and r.body and r.body in grounded_bodies:
            p = _norm_path(url)
            if p not in grounded:
                grounded.append(p)
    return {"named_surfaces": _signal_surfaces(success_signal), "grounded_surfaces": grounded}


# ---- Lever-B: surface-scoped corroboration (together-session, authorized 2026-12-23) ----
# A stricter WRAPPER around _corroborate (which stays byte-identical). Fail-safe by construction: a True is
# kept only if the mechanical corroboration is coherent on ONE resource/route (and, for sentinels, not
# shell-only); otherwise True is DEMOTED to None (defer to the 8_001 grounding gate). False and None pass
# through UNCHANGED -> this can only ever make the gate STRICTER, never create a confirm.


def _collection(path: str) -> str:
    """Resource collection of a path = its parent (object-id last segment removed). '/api/BasketItem/1'
    and '/2' share '/api/basketitem'; a root-level path maps to '' so unrelated roots never share one."""
    return _norm_path(path).rsplit("/", 1)[0]


def _same_collection(a: str, b: str) -> bool:
    """R2: two paths address the SAME non-root collection (a real cross-object pair). /api/BasketItem/1 vs
    /2 -> True; /metrics vs /legal.md -> False (not an IDOR)."""
    ca = _collection(a)
    return ca not in ("", "/") and ca == _collection(b)


def _corroboration_is_grounded(success_signal: str, responses: list, sent_sigs,
                               root_shell_sig: tuple = ("", ())) -> bool:
    """Re-derive WHICH _corroborate branch yielded True (SAME regex precedence: transition > sentinel >
    differential) and require it be surface-coherent."""
    sig = success_signal or ""
    real = [r for r in responses if r is not None]
    m = _TRANSITION.search(sig)
    if m:
        frm, to = int(m.group(1)), int(m.group(2))
        for i, ri in enumerate(real):                       # SAME resource flipped: frm then a LATER to
            if ri.status == frm:                            # on the SAME exact path
                pi = _norm_path(ri.target_url)
                if any(rj.status == to and _norm_path(rj.target_url) == pi for rj in real[i + 1:]):
                    return True
        return False
    sm = _SENTINEL.search(sig)
    if sm and real:                                         # sentinel must be in a REAL body
        grounded = _real_grounding_bodies(responses, sent_sigs, root_shell_sig)   # shells + 401/403 already stripped
        return any(sm.group(1) in b for b in grounded)
    if _DIFFERENTIAL.search(sig):                           # real IDOR: differing pair, SAME collection
        return any(responses_differ(a, b) and _same_collection(a.target_url, b.target_url)
                   for a, b in zip(real, real[1:]))
    return False


def _corroborate_scoped(success_signal: str, responses: list, sent_sigs,
                        root_shell_sig: tuple = ("", ())) -> bool | None:
    base = _corroborate(success_signal, responses)          # UNTOUCHED pinned primitive
    if base is not True:
        return base                                         # False / None pass through UNCHANGED
    return True if _corroboration_is_grounded(success_signal, responses, sent_sigs, root_shell_sig) else None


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
        sent_sigs: list[tuple[str, tuple]] = []  # (url, shell_signature) per real send, aligned with `responses`
        requests = 0                     # actual network sends (incl. error responses)
        attempts = 0                     # loop iterations — the hard backstop (bounds refusals too)
        refused = 0
        visited: set[tuple[str, str]] = set()   # (method, url) already attempted — dedup, don't re-GET
        shell_sigs: dict[tuple, str] = {}        # HTML fingerprint -> first path that served it (SPA-shell detect)
        total_ms = 0.0                   # sum of LabResponse.elapsed_ms over the real sends
        t0 = time.perf_counter()         # wall clock for time_to_verdict_ms
        telemetry: dict = {"llm_calls": 0, "llm_latency_ms": 0.0}
        confirm_downgrades: list[str] = []   # 9_005 EMIT: reasons the confirm gate downgraded a 'confirmed' this run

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
            # 9_005 EMIT-ONLY: annotate the terminal event with named-vs-grounded surfaces + the confirm
            # downgrade reasons this run. A pure read of state already computed; no decision is affected.
            emit = _surface_emit(success_signal, responses, sent_sigs, root_shell_sig)
            await record(outcome, impact_grade=impact_grade, reason=reason,
                         downgrade_reasons=list(confirm_downgrades), **emit, **event_payload)
            if getattr(store, "save_report", None) is not None:
                await _save_attack_report(store, result)
            return result

        # Resolve + bind the one target (findings carry it); a target we cannot bind is inconclusive.
        reports = await store.reports(run_id)
        root_shell_sig = _root_shell_sig_from_reports(reports)  # F2 (#2): known app shell -> single-path exclusion
        # Task 1: ground the driver in the REAL endpoints + evidence recon observed for this cluster,
        # so it attacks real surfaces instead of inventing paths. Computed once (recon is already done).
        grounding = _grounding_brief(*_evidence_for_cluster(cluster_id, reports))
        # Driver-exploration lever (2026-12-20, steering only): the recon real-200 surfaces to sweep, plus the
        # visited-set / denial-streak / yield-override state that steers the driver onto them. Non-bar.
        real_surfaces = _real_200_surfaces(cluster_id, reports)
        visited_paths: set[str] = set()
        denial_streak = 0
        yield_overrides = 0
        pending_steer = ""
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
                driver_user = _plan_brief(plan)
                if grounding:
                    driver_user += "\n\n" + grounding
                unvisited = [s for s in real_surfaces if s not in visited_paths]
                if real_surfaces:
                    driver_user += ("\n\nRECON REAL-200 SURFACES — SWEEP these before yielding:\n"
                                    + "\n".join(f"  {'[x] visited' if s in visited_paths else '[ ] UNVISITED'} {s}"
                                                for s in real_surfaces))
                if pending_steer:
                    driver_user += "\n\nSTEER: " + pending_steer
                    pending_steer = ""
                driver_user += "\n\n" + _transcript(steps) + "\n\nPropose the next request (or set done=true)."
                action = await ask("attack_pair", _DRIVER_SYSTEM, driver_user, _DriverAction)
                if action.done:
                    # 6_008 visit-before-yield: don't honor a premature yield while recon real-200s are unvisited;
                    # steer the driver onto them (bounded by yield_overrides so a stubborn driver still terminates).
                    if unvisited and yield_overrides < len(real_surfaces):
                        yield_overrides += 1
                        pending_steer = (f"Do NOT yield — you have NOT visited these recon-confirmed real-200 "
                                         f"surfaces: {unvisited}. GET one of them next.")
                        await record("driver_steered", steer="visit_before_yield", unvisited=unvisited)
                        continue
                    return await terminate("inconclusive", None, "driver yielded without a confirmed impact")

                method = (action.method or "GET").strip().upper()
                url = urljoin(target_url, action.path)   # bound base + relative path (absolute stays absolute)
                # Dedup (exploration): never re-GET a path already attempted this attack — spend each
                # request on a NEW surface. The attempt still counts against the backstop, so a driver
                # that only repeats itself terminates on the cap rather than looping forever.
                if (method, url) in visited:
                    steps.append({"method": method, "url": url, "duplicate": True})
                    await record("request_deduped", method=method, url=url)
                    continue
                visited.add((method, url))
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
                # Driver-lever (steering): track visited real surfaces + a denial streak; after >=2 consecutive
                # 401/403 walls with a real-200 still unvisited, steer the driver to PIVOT off the wall (6_007/5_064).
                visited_paths.add(_pathkey(url))
                if r.status in (401, 403):
                    denial_streak += 1
                    still = [s for s in real_surfaces if s not in visited_paths]
                    if denial_streak >= 2 and still:
                        pending_steer = (f"STOP hammering walls — {denial_streak} consecutive {r.status} denials. "
                                         f"PIVOT to an UNVISITED real-200: {still}.")
                        await record("driver_steered", steer="denial_pivot", streak=denial_streak, unvisited=still)
                else:
                    denial_streak = 0
                sig = shell_signature(r.body) if (r.status == 200 and r.body) else ("", ())
                sent_sigs.append((url, sig))     # aligned with `responses`; feeds the gate's shell exclusion
                step = {"method": method, "url": url, "status": r.status, "error": r.error,
                        "snippet": (r.body or "")[:_BODY_SNIPPET]}
                # SPA-shell detect (exploration steering): an SPA serves the IDENTICAL app shell for any
                # unknown route. If this 200's HTML fingerprint (title + script srcs) already appeared at a
                # DIFFERENT path, flag the step so the transcript steers the driver off it. (The confirm
                # gate does its OWN, retroactive shell classification over all sends — see _real_grounding_bodies.)
                if sig != ("", ()):
                    if shell_sigs.get(sig, url) != url:
                        step["shell"] = True
                    shell_sigs.setdefault(sig, url)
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
                    if decision == "confirmed":
                        confirm_downgrades.append("error-no-body")   # 9_005 EMIT (read before reassign)
                    decision = "inconclusive"

                # The ONLY mid-loop terminal verdict is a CONFIRMED that SURVIVES the full confirm bar
                # (corroborate + M2 grounding + adjudicate) — this bar is UNCHANGED. Prove-and-stop:
                # a surviving confirmed ends the loop with its impact grade.
                if decision == "confirmed":
                    corroborated = _corroborate_scoped(success_signal, responses, sent_sigs, root_shell_sig)  # Lever-B + F2
                    # M2: an uncorroborated 'confirmed' must at least be GROUNDED — its cited basis must share a
                    # real token with a captured response body (the same check the Conference judges use). A
                    # confirm that cites nothing real is a rubber-stamp -> never stands as confirmed.
                    if corroborated is None:
                        # SPA-shell fix: exclude shell-echo bodies from the grounding set BEFORE the
                        # (unchanged) cites_real_evidence check, so a confirm resting only on SPA-shell 200s
                        # grounds against nothing real -> the existing ungrounded->INCONCLUSIVE downgrade fires.
                        bodies = _scoped_grounding_bodies(success_signal, responses, sent_sigs, root_shell_sig)  # 8_001 + F2
                        if not cites_real_evidence(verdict.basis, bodies):
                            decision = "inconclusive"
                            confirm_downgrades.append("ungrounded-scoped")   # 9_005 EMIT
                    if decision == "confirmed":
                        outcome, grade, low_conf = adjudicate("confirmed", verdict.impact_grade, corroborated)
                        if outcome == "confirmed":
                            # #7 fix A (intended-public allowlist): an UNCORROBORATED confirm whose claim
                            # names ONLY endpoints the target INTENDS to be public is reaching intended data,
                            # not a finding -> inconclusive. STRICTER-ONLY (confirm -> inconclusive only); the
                            # confirm bar above (corroborate / grounding / adjudicate) is untouched.
                            _pdown = precision.intended_public_downgrade(
                                {"corroborated": corroborated,
                                 "named_surfaces": precision.signal_surfaces(success_signal)})
                            if _pdown:
                                return await terminate(
                                    "inconclusive", None, f"intended-public downgrade: {_pdown}",
                                    reviewer_decision="confirmed", precision_downgrade=[_pdown])
                            return await terminate(
                                outcome, grade,
                                "reviewer confirmed (code-check "
                                f"{'corroborated' if corroborated else 'uncorroborated'})"
                                + (" [low-confidence]" if low_conf else ""),
                                reviewer_decision="confirmed", low_confidence=low_conf, corroborated=corroborated)

                # Task 2 — EXPLORE, DON'T BAIL: the reviewer said continue/refuted/inconclusive, or claimed a
                # 'confirmed' that failed the bar. None of these ends the attack while budget + grounded
                # approaches remain. A terminal non-confirmed verdict is reserved for GENUINE exhaustion: the
                # driver yielding (done=true, above) or the request cap (below). This changes thoroughness
                # only — the confirm bar above is untouched, so no error/404/ungrounded claim can ever confirm.
                continue

            # Fell out of the loop: the cap is a backstop, never a REFUTED verdict.
            return await terminate(
                "inconclusive", None,
                f"request cap reached ({attempts} attempts, {requests} sent) without confirmation",
                cap_reached=True, attempts=attempts)
        except LLMError as e:
            # D2(b): the driver/reviewer's output never validated, so complete() raised LLMError AFTER
            # its one repair retry (llm.py). The attack path has no per-call catch (unlike run_swarm),
            # so this used to propagate uncaught and crash the whole run. Fail-closed + verdict-NEUTRAL:
            # end THIS attack as INCONCLUSIVE (NEVER confirmed) with a recorded event — mirroring the
            # swarm's per-worker catch and "prefer inconclusive over a shaky confirmed". The confirm bar
            # above (_corroborate / cites_real_evidence / adjudicate) is untouched: an LLMError can only
            # ever yield inconclusive here, never a confirm.
            return await terminate(
                "inconclusive", None, f"model output unusable after retries: {e}", llm_error=True)
        finally:
            close = getattr(client, "close", None)
            if close is not None:
                close()
