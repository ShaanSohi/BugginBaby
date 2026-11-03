"""One independent ideator (DESIGN §4): observe -> hypothesize -> record, as a LangGraph.

Identity is a {vuln_class, persona} pair from config/matrix.yaml. Recon goes through LabClient
(governed, loopback-only). The hypothesize node is built WITHOUT any network client — the
model reasons over the observation text only, and its suggested_test is a plan for a later
executor, never something this agent runs. Reasoning is a required, first-class field.
"""
from dataclasses import asdict
from pathlib import Path
from typing import Any, TypedDict

import yaml
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from bugginbaby.governor import Mode, govern
from bugginbaby.labclient import LabClient, Refused
from bugginbaby.llm import LLMError, complete
from bugginbaby.recon import Observation, observe
from bugginbaby.store import Store

MATRIX_YAML = Path(__file__).resolve().parent.parent / "config" / "matrix.yaml"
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
    confidence: float = Field(ge=0, le=1)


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
no simplification. Confidence reflects how strongly the observed evidence supports the hypothesis."""


def build_ideator(client: LabClient, store: Store, llm=complete):
    matrix = load_matrix()

    def observe_node(s: State) -> State:
        def log(r):
            store.event(s["run_id"], "http_request", s["agent"], target_url=r.target_url, endpoint=r.endpoint,
                        status=r.status, elapsed_ms=round(r.elapsed_ms, 2), bytes=len(r.body), truncated=r.truncated,
                        error=r.error)
        obs = observe(s["target_url"], client, max_requests=s["max_requests"], on_request=log)
        store.event(s["run_id"], "recon_complete", s["agent"], requests=obs.requests, status=obs.status,
                    api_paths=len(obs.api_paths), probed=len(obs.probed), refused=obs.refused,
                    truncated_bodies=obs.truncated_bodies)
        return {"observation": obs}

    def make_hypothesize(llm, store, matrix):  # no client in scope: capability absence
        def hypothesize(s: State) -> State:
            system = system_prompt(matrix["vuln_classes"][s["vuln_class"]], matrix["personas"][s["persona"]])
            hyp, stats = llm(ROLE, system, s["observation"].summary(), Hypothesis)
            store.event(s["run_id"], "llm_call", s["agent"], **asdict(stats))
            return {"hypothesis": hyp, "stats": stats}
        return hypothesize

    def record_node(s: State) -> State:
        obs, hyp = s["observation"], s["hypothesis"]
        report = {"target": s["target_url"], "vuln_class": s["vuln_class"], "persona": s["persona"],
                  "model": s["stats"].model, **hyp.model_dump(),
                  "recon_summary": f"{obs.requests} GET requests via the loopback gateway; root status {obs.status}; "
                                   f"{len(obs.api_paths)} API paths referenced in scripts; {len(obs.probed)} probed; "
                                   f"{len(obs.refused)} off-origin/refused URLs logged, not fetched."}
        path = store.save_report(s["run_id"], s["agent"], report)
        store.event(s["run_id"], "report_saved", s["agent"], path=str(path))
        return {"report_path": path}

    g = StateGraph(State)
    g.add_node("observe", observe_node)
    g.add_node("hypothesize", make_hypothesize(llm, store, matrix))
    g.add_node("record", record_node)
    g.add_edge(START, "observe")
    g.add_edge("observe", "hypothesize")
    g.add_edge("hypothesize", "record")
    g.add_edge("record", END)
    return g.compile()


def run_ideator(target_url: str, vuln_class: str, persona: str, *, store: Store, client: LabClient,
                llm=complete, govern=None, max_requests: int = 25) -> Path:
    matrix = load_matrix()
    if vuln_class not in matrix["vuln_classes"] or persona not in matrix["personas"]:
        raise ValueError(f"unknown ids; valid vuln classes: {sorted(matrix['vuln_classes'])}; "
                         f"valid personas: {sorted(matrix['personas'])}")
    gate = govern if govern is not None else globals()["govern"]  # module lookup: patchable in tests
    agent = f"{vuln_class}.{persona}"
    run_id = store.start_run(target_url)
    store.event(run_id, "run_started", agent, target=target_url, vuln_class=vuln_class, persona=persona,
                max_requests=max_requests)
    decision = gate(target_url)
    store.event(run_id, "governor_decision", agent, mode=decision.mode.value, reason=decision.reason,
                endpoint=decision.endpoint)
    try:
        if decision.mode is not Mode.LAB or decision.endpoint is None:
            raise Refused(decision.reason, decision)
        state = build_ideator(client, store, llm).invoke({
            "run_id": run_id, "agent": agent, "target_url": target_url, "vuln_class": vuln_class,
            "persona": persona, "max_requests": max_requests})
    except Refused:
        store.finish_run(run_id, "refused")
        store.event(run_id, "run_finished", agent, status="refused")
        raise
    except LLMError as e:
        store.event(run_id, "llm_error", agent, error=str(e))
        store.finish_run(run_id, "llm_error")
        store.event(run_id, "run_finished", agent, status="llm_error")
        raise
    except Exception as e:
        store.event(run_id, "error", agent, error=f"{type(e).__name__}: {e}")
        store.finish_run(run_id, "error")
        store.event(run_id, "run_finished", agent, status="error")
        raise
    store.finish_run(run_id, "ok")
    store.event(run_id, "run_finished", agent, status="ok")
    return state["report_path"]
