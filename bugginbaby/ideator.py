"""One independent ideator (DESIGN §4): observe -> hypothesize -> record, as a LangGraph.

Identity is a {vuln_class, persona} pair from config/matrix.yaml. Recon goes through LabClient
(governed, loopback-only). The hypothesize node is built WITHOUT any network client — the
model reasons over the observation text only, and its suggested_test is a plan for a later
executor, never something this agent runs. Reasoning is a required, first-class field.

Async since M3: nodes are coroutines; the synchronous LabClient and model call run in worker
threads. `checkpoint` is awaited only at step BOUNDARIES (before observe, hypothesize, record),
so the pool can hold an agent between steps but never interrupts one mid-step.
"""
import asyncio
import re
import time
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any, TypedDict

import yaml
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field, field_validator

from bugginbaby.governor import Mode, govern
from bugginbaby.labclient import LabClient, Refused
from bugginbaby.llm import CallStats, LLMError, complete
from bugginbaby.pool import PoolConfig, Throughput, run_pool
from bugginbaby.recon import Observation, evidence_line, observe, sanitize_evidence
from bugginbaby.resources import ResourceSample, make_sampler
from bugginbaby.store import Store

MATRIX_YAML = Path(__file__).resolve().parent.parent / "config" / "matrix.yaml"
ROSTER_YAML = Path(__file__).resolve().parent.parent / "config" / "roster.yaml"
ROLE = "ideator"


class Hypothesis(BaseModel):
    """The model's output contract. Field order is generation order: evidence and reasoning
    are written BEFORE the claim and the confidence, so the claim is argued, not rationalized."""
    observed_evidence: list[str] = Field(min_length=1, max_length=10,
                                         description="Concrete facts from the observation that this rests on.")
    reasoning: str = Field(min_length=80, description="Why the evidence suggests the hypothesis; technical.")
    hypothesis: str = Field(min_length=20, description="One specific, testable vulnerability hypothesis.")
    affected_endpoints: list[str] = Field(description="Paths involved, as seen in the observation.")
    suggested_test: str = Field(min_length=10, description="How a separate executor could confirm it.")
    confidence: float = Field(description="Self-reported; DISPLAY-ONLY, never aggregated into judgment.")

    @field_validator("observed_evidence", mode="before")
    @classmethod
    def _cap_evidence(cls, v):
        # json-mode has no grammar cap, so a 3B over-enumerates. max_length=10 keeps 'maxItems: 10' in the
        # schema-in-prompt (nudging compactness so the model leaves budget for the other fields), and this
        # BEFORE-validator truncates to 10 so any finding that parses is KEPT, never dropped over the cap.
        return v[:10] if isinstance(v, list) else v

    @field_validator("confidence")
    @classmethod
    def _clamp_confidence(cls, v: float) -> float:
        # confidence is DISPLAY-ONLY (containment invariant: never aggregated into the clamp/judgment).
        # A small model sometimes emits a percentage (>1) or a negative; sanitize it into [0,1] so the
        # whole finding is KEPT rather than dropped over an unused display field. Flow is unchanged.
        return max(0.0, min(1.0, v))


# Affirmative assertions that a sensitive resource is reachable without proper auth. A plain negation
# ("no unauthenticated access demonstrated ... auth is enforced") must NOT match — that is the demotion.
_ACCESS_CLAIM = re.compile(
    r"(unauthorized access|without authentication|without auth\b|no authentication\b|missing auth|"
    r"lacks auth|broken access control|\bidor\b|enumerate\b|publicly (accessible|readable)|"
    r"(exposed|readable|accessible) without|sensitive (data|files?|information) (is|are|exposed|leak)|"
    r"\bleak(s|ed|ing)?\b)", re.I)
# Paths whose 200 is legitimately public, so it is NOT evidence of broken access (root, catalog, assets).
_PUBLIC_OK = re.compile(r"(^/$|/products|/api/Products|/rest/products|\.(js|css|png|jpe?g|svg|ico|woff2?|map)$)", re.I)


def claims_unauth_access(text: str) -> bool:
    """Does this text AFFIRMATIVELY claim a sensitive resource is reachable without proper auth?"""
    return bool(_ACCESS_CLAIM.search(text or ""))


def _norm(path: str) -> str:
    return re.sub(r"\{[^}]*\}", "", (path or "").split("?")[0]).rstrip("/").lower()


def _bound_claim(s: str, cap: int = 400) -> str:
    """Bound a model-authored claim for the 3B judges: collapse degenerate character runs and length so a
    pathological hypothesis cannot drive the prioritizer into a token-repeat loop. Prose and punctuation
    are preserved (unlike evidence sanitize) so the claim stays human-readable."""
    s = re.sub(r"(.)\1{3,}", r"\1", s or "")
    return " ".join(s.split())[:cap]


def honest_evidence(hyp: "Hypothesis", obs: Observation) -> "Hypothesis":
    """Grounding check at the SOURCE (mirrors the confidence-clamp / evidence-truncate validators; touches
    neither the conference nor the confirm bar). Rewrites observed_evidence to the REAL status-tagged
    responses for the cited endpoints, and DEMOTES an unauthorized-access / exposure claim that rests only
    on 401/403 (auth enforced) — a real finding needs a sensitive resource that returned 200 unauthenticated."""
    by: dict[str, dict] = {}
    for e in obs.probed:
        by.setdefault(_norm(e["path"]), e)
    cited, seen = [], set()
    for p in hyp.affected_endpoints:
        k = _norm(p)
        if k in by and k not in seen:
            seen.add(k)
            cited.append(by[k])
    ev = [evidence_line(e) for e in cited][:10] or [sanitize_evidence(e, 80) for e in hyp.observed_evidence][:10]
    # A real unauthenticated exposure needs a sensitive path that returned 200 — but NOT a SPA-shell 200
    # (recon flags shell=True when the body merely echoes the app shell the server returns for any unknown
    # route). A shell-200 is not a real resource, so a claim resting only on one is demoted, like a 401-only claim.
    has_unauth_200 = any(e["status"] == 200 and not _PUBLIC_OK.search(e["path"]) and not e.get("shell")
                         for e in cited)
    hypothesis = hyp.hypothesis
    if claims_unauth_access(hypothesis) and not has_unauth_200:
        paths = ", ".join(e["path"] for e in cited) or ", ".join(hyp.affected_endpoints[:4]) or "the probed endpoints"
        statuses = ", ".join(sorted({str(e["status"]) for e in cited})) or "no 200"
        hypothesis = (f"No unauthenticated access demonstrated: probed {paths} returned {statuses} to "
                      f"unauthenticated recon; authentication is enforced (not a broken-access finding).")
    return hyp.model_copy(update={"observed_evidence": ev, "hypothesis": _bound_claim(hypothesis)})


class State(TypedDict, total=False):
    run_id: str
    agent: str
    target_url: str
    vuln_class: str
    persona: str
    max_requests: int
    observation: Observation
    hypothesis: Hypothesis
    stats: Any
    report_path: Path


def load_matrix(path: Path = MATRIX_YAML) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def system_prompt(vuln_class: dict, persona: dict) -> str:
    return f"""You are an independent ideator in BugginBaby, a multi-agent web-security analysis system.

Vulnerability class you hunt: {vuln_class['name']}
{vuln_class['brief']}

Persona you think as: {persona['name']}
{persona['brief']}

Rules of engagement (lab): the target is a deliberately vulnerable application owned by the operator,
running on a sealed lab network. Your role is observation and hypothesis only. You do not send requests
and cannot execute anything; reconnaissance has already been done and is given to you below. Your
suggested_test is a plan for a separate executor.

Task: form ONE specific, testable hypothesis in your vulnerability class, as your persona would.
Ground every claim in the observation: cite concrete evidence (paths, status codes, headers, response
text). Do not invent endpoints or responses that are not in the observation. Register: fully technical,
no simplification. Confidence reflects how strongly the observed evidence supports the hypothesis.

Record each observed_evidence item as the REAL response recon saw: `GET <path> -> <status> <short tag>`,
copied from the "observed responses" in the recon below — NEVER a bare path with the status stripped off.
A 401 or 403 means authentication IS enforced on that path: that is NOT broken access. Claim unauthorized
access / broken access control / sensitive data exposure ONLY for a resource that returned 200 to the
unauthenticated recon (a real differential); if the evidence shows only 401/403, say auth is enforced."""


async def _no_checkpoint() -> None:
    return None


def build_ideator(client: LabClient, store: Store, llm=complete, *,
                  checkpoint: Callable[[], Awaitable[None]] = _no_checkpoint,
                  on_llm: Callable[[CallStats], None] = lambda stats: None):
    matrix = load_matrix()

    async def observe_node(s: State) -> State:
        await checkpoint()

        async def log(r):
            await store.event(s["run_id"], "http_request", s["agent"], target_url=r.target_url, endpoint=r.endpoint,
                              status=r.status, elapsed_ms=round(r.elapsed_ms, 2), bytes=len(r.body),
                              truncated=r.truncated, error=r.error)
        obs = await observe(s["target_url"], client, max_requests=s["max_requests"], on_request=log)
        await store.event(s["run_id"], "recon_complete", s["agent"], requests=obs.requests, status=obs.status,
                          api_paths=len(obs.api_paths), probed=len(obs.probed), refused=obs.refused,
                          truncated_bodies=obs.truncated_bodies)
        return {"observation": obs}

    def make_hypothesize(llm, store, matrix, checkpoint, on_llm):  # no client in scope: capability absence
        async def hypothesize(s: State) -> State:
            await checkpoint()
            system = system_prompt(matrix["vuln_classes"][s["vuln_class"]], matrix["personas"][s["persona"]])
            hyp, stats = await asyncio.to_thread(llm, ROLE, system, s["observation"].summary(), Hypothesis)
            on_llm(stats)
            await store.event(s["run_id"], "llm_call", s["agent"], **asdict(stats))
            return {"hypothesis": hyp, "stats": stats}
        return hypothesize

    async def record_node(s: State) -> State:
        await checkpoint()
        obs = s["observation"]
        hyp = honest_evidence(s["hypothesis"], obs)  # truthful status-tagged evidence; demote 401-only claims
        report = {"target": s["target_url"], "vuln_class": s["vuln_class"], "persona": s["persona"],
                  "model": s["stats"].model, **hyp.model_dump(),
                  "root_shell_sig": [obs.root_shell_sig[0], list(obs.root_shell_sig[1])],  # F2 (#2): for the attack gate
                  "recon_summary": f"{obs.requests} GET requests via the loopback gateway; root status {obs.status}; "
                                   f"{len(obs.api_paths)} API paths referenced in scripts; {len(obs.probed)} probed; "
                                   f"{len(obs.refused)} off-origin/refused URLs logged, not fetched."}
        path = await store.save_report(s["run_id"], s["agent"], report)
        await store.event(s["run_id"], "report_saved", s["agent"], path=str(path))
        return {"report_path": path}

    g = StateGraph(State)
    g.add_node("observe", observe_node)
    g.add_node("hypothesize", make_hypothesize(llm, store, matrix, checkpoint, on_llm))
    g.add_node("record", record_node)
    g.add_edge(START, "observe")
    g.add_edge("observe", "hypothesize")
    g.add_edge("hypothesize", "record")
    g.add_edge("record", END)
    return g.compile()


def check_ids(vuln_class: str, persona: str) -> None:
    matrix = load_matrix()
    if vuln_class not in matrix["vuln_classes"] or persona not in matrix["personas"]:
        raise ValueError(f"unknown ids {vuln_class!r}/{persona!r}; valid vuln classes: "
                         f"{sorted(matrix['vuln_classes'])}; valid personas: {sorted(matrix['personas'])}")


async def ideate(run_id: str, vuln_class: str, persona: str, *, target_url: str, store: Store,
                 client: LabClient, llm=complete, max_requests: int = 25,
                 checkpoint: Callable[[], Awaitable[None]] = _no_checkpoint,
                 on_llm: Callable[[CallStats], None] = lambda stats: None) -> Path:
    """One agent inside an existing run. Records its own llm_error/error event, then re-raises."""
    agent = f"{vuln_class}.{persona}"
    try:
        state = await build_ideator(client, store, llm, checkpoint=checkpoint, on_llm=on_llm).ainvoke({
            "run_id": run_id, "agent": agent, "target_url": target_url, "vuln_class": vuln_class,
            "persona": persona, "max_requests": max_requests})
    except Refused:
        raise
    except LLMError as e:
        await store.event(run_id, "llm_error", agent, error=str(e))
        raise
    except Exception as e:
        await store.event(run_id, "error", agent, error=f"{type(e).__name__}: {e}")
        raise
    return state["report_path"]


async def run_ideator(target_url: str, vuln_class: str, persona: str, *, store: Store,
                      client_factory: Callable[[str], LabClient] = LabClient,
                      llm=complete, govern=None, max_requests: int = 25) -> Path:
    """A single-agent run (the M2 shape and events). The client is created only after the run's
    governor gate passes, so a refused target is always recorded as a refused run."""
    check_ids(vuln_class, persona)
    gate = govern if govern is not None else globals()["govern"]  # module lookup: patchable in tests
    agent = f"{vuln_class}.{persona}"
    run_id = await store.start_run(target_url)
    await store.event(run_id, "run_started", agent, target=target_url, vuln_class=vuln_class, persona=persona,
                      max_requests=max_requests)
    decision = gate(target_url)
    await store.event(run_id, "governor_decision", agent, mode=decision.mode.value, reason=decision.reason,
                      endpoint=decision.endpoint)
    status, client = "error", None
    try:
        if decision.mode is not Mode.LAB or decision.endpoint is None:
            raise Refused(decision.reason, decision)
        client = await asyncio.to_thread(client_factory, target_url)
        path = await ideate(run_id, vuln_class, persona, target_url=target_url, store=store, client=client,
                            llm=llm, max_requests=max_requests)
        status = "ok"
        return path
    except Refused:
        status = "refused"
        raise
    except LLMError:
        status = "llm_error"
        raise
    except asyncio.CancelledError:
        status = "interrupted"
        raise
    finally:
        if client is not None:
            client.close()
        await store.finish_run(run_id, status)
        await store.event(run_id, "run_finished", agent, status=status)


def load_roster(path: Path = ROSTER_YAML) -> list[tuple[str, str]]:
    """The {vuln_class, persona} pairs to run, validated against the matrix: no empty roster,
    no unknown ids, no duplicate pair (each agent name is a report filename within a run)."""
    entries = (yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}).get("roster") or []
    if not entries:
        raise ValueError(f"roster {path} is empty")
    try:
        roster = [(e["vuln_class"], e["persona"]) for e in entries]
    except (KeyError, TypeError) as e:
        raise ValueError(f"roster entries need vuln_class and persona ({e})") from None
    for vc, persona in roster:
        check_ids(vc, persona)
    if len(set(roster)) != len(roster):
        raise ValueError("roster has duplicate {vuln_class, persona} pairs")
    return roster


async def _summary(store: Store, run_id: str, results: list, started: float) -> dict:
    events = await store.events(run_id)
    calls = [e["payload"] for e in events if e["kind"] == "llm_call"]
    timed = [c for c in calls if c.get("server_ms")]
    server = sum(c["server_ms"] for c in timed)
    ok = sum(1 for _, st in results if st == "ok")
    return {
        "run_id": run_id,
        "status": "ok" if results and ok == len(results) else ("failed" if ok == 0 else "partial"),
        "agents": dict(Counter(st for _, st in results)),
        "failures": {agent: st for agent, st in results if st != "ok"},  # 9_025: which ideator failed + its status
        "max_concurrent": max((e["payload"]["running"] for e in events if e["kind"] == "agent_started"), default=0),
        "wall_s": round(time.monotonic() - started, 1),
        "requests": sum(1 for e in events if e["kind"] == "http_request"),
        "mean_llm_s": round(sum(c["latency_ms"] for c in calls) / len(calls) / 1000, 1) if calls else None,
        "mean_queue_ratio": round(sum(c["queue_ms"] for c in timed) / server, 2) if server else None,
        "tokens_per_s": round(sum(c["completion_tokens"] or 0 for c in timed) / (server / 1000), 1) if server else None,
    }


async def run_swarm(target_url: str, roster: list[tuple[str, str]], *, store: Store, pool_cfg: PoolConfig,
                    llm=complete, govern=None, client_factory: Callable[[str], LabClient] = LabClient,
                    sample: Callable[[], ResourceSample] | None = None, max_requests: int = 25,
                    observer: Callable[[str, str, dict], None] = lambda kind, agent, payload: None) -> dict:
    """One run, many ideators, through the adaptive pool. Every agent gets its OWN LabClient,
    bound to the target and pinned to its gateway port; the target is gated once up front."""
    for vc, persona in roster:
        check_ids(vc, persona)
    gate = govern if govern is not None else globals()["govern"]
    spec = {f"{vc}.{persona}": (vc, persona) for vc, persona in roster}
    run_id = await store.start_run(target_url)

    async def record(event_kind: str, agent: str, **payload) -> None:
        await store.event(run_id, event_kind, agent, **payload)
        observer(event_kind, agent, payload)

    await record("run_started", "swarm", run_kind="swarm", target=target_url, roster=list(spec),
                 pool=pool_cfg.model_dump(), max_requests=max_requests)
    decision = gate(target_url)
    await record("governor_decision", "swarm", mode=decision.mode.value, reason=decision.reason,
                 endpoint=decision.endpoint)
    throughput = Throughput(pool_cfg.queue.window_calls)
    started, status, summary = time.monotonic(), "error", None

    async def worker(agent: str, checkpoint) -> str:
        vc, persona = spec[agent]
        try:
            client = await asyncio.to_thread(client_factory, target_url)
        except Refused as e:
            await record("refused", agent, reason=e.reason)
            return "refused"
        try:
            await ideate(run_id, vc, persona, target_url=target_url, store=store, client=client, llm=llm,
                         max_requests=max_requests, checkpoint=checkpoint, on_llm=throughput.record)
            return "ok"
        except Refused as e:
            await record("refused", agent, reason=e.reason)
            return "refused"
        except LLMError:
            return "llm_error"  # ideate already recorded the llm_error event
        finally:
            client.close()

    async def on_event(event_kind: str, **payload) -> None:
        await record(event_kind, payload.get("item", "pool"), **payload)

    try:
        if decision.mode is not Mode.LAB or decision.endpoint is None:
            status = "refused"
            raise Refused(decision.reason, decision)
        results = await run_pool(list(spec), worker, cfg=pool_cfg, sample=sample or make_sampler(),
                                 throughput=throughput, on_event=on_event)
        summary = await _summary(store, run_id, results, started)
        status = summary["status"]
        return summary
    except asyncio.CancelledError:
        status = "interrupted"
        raise
    finally:
        await store.finish_run(run_id, status)
        await record("run_finished", "swarm", status=status, summary=summary)
