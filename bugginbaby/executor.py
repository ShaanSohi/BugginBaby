"""The attack-pair executor interface and the selection seam (DESIGN §M5).

The milestone's load-bearing rule lives here, in code, not in a prompt: WHICH executor attacks a
target is decided by the governor's mode for that target, and by nothing else — not the plan, not a
ranked finding, not anything the target said. `Mode.LAB` -> the lab executor (the real attack pair,
Task 5); ANY other mode (today `Mode.REFUSE`, a future `Mode.FIELD` in M8) -> the field executor, a
pure refusing stub (Task 3). The default is refusal, so an external target can only ever get the
field stub; a new mode added later still routes to field until someone deliberately changes this.

This module imports ONLY `bugginbaby.*` and stdlib (no socket/httpx/subprocess/...), so it never
becomes a second network path — `test_only_labclient_touches_the_network` enforces that. The
concrete executors are NOT imported at module top: `lab_executor.py` imports this module, so a top
import would cycle. `select_executor` resolves the real-class defaults lazily, inside the function
body, and only when a caller did not inject one.
"""
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, Protocol

from bugginbaby.conference import Plan, RankedItem
from bugginbaby.governor import Decision, Mode, govern

# The four terminal verdicts an executor may report. "refused" is the field stub's only outcome;
# the lab pair reports one of the other three (see verdict adjudication, Task 4).
Outcome = Literal["confirmed", "refuted", "inconclusive", "refused"]


@dataclass(frozen=True)
class ExecutionResult:
    """What every executor returns — one verdict on one planned cluster. Frozen: once an executor
    has reported, its result is an immutable record for the store and the human."""
    run_id: str
    cluster_id: str
    outcome: Outcome
    impact_grade: str | None
    success_signal: str
    evidence: list[dict]
    telemetry: dict
    requests: int
    reason: str


class Executor(Protocol):
    """The shared shape of both executors. `execute` reads the stored `plan`/`ranked_item` for a
    cluster and returns an `ExecutionResult`; the field stub refuses without touching the store's
    network path, the lab pair runs the bounded attack loop (Task 5)."""

    async def execute(self, run_id: str, plan: Plan, ranked_item: RankedItem, *, store) -> ExecutionResult:
        ...


class FieldExecutor:
    """The executor for every non-LAB target — a structurally-inert refusing stub (DESIGN §M5, Gate 2).

    Field-mode execution is NOT built, and the "demonstrate full access" latitude is the lab executor's
    alone: it must never reach this path. So this class exploits nothing and is SHAPED that way, which
    `test_field_executor_structural.py` enforces by AST-walking the class body: no `.send`/`.get` call,
    no `LabClient`, no request loop, no `asyncio.to_thread`. `execute` just reports a terminal refusal —
    it never constructs a client, never dials, never raises. If field mode is ever built (M8), it is a
    deliberate, separately-reviewed change to THIS shape, not a quiet edit the gate would miss.
    """

    async def execute(self, run_id: str, plan: Plan, ranked_item: RankedItem, *, store, **_) -> ExecutionResult:
        # `**_` tolerates the ranked-plan wrapper's shared-budget hint (max_requests) without acting on
        # it — the field stub never dials, so a budget is moot; it still just reports a terminal refusal.
        return ExecutionResult(
            run_id=run_id,
            cluster_id=getattr(ranked_item, "cluster_id", None) or getattr(plan, "cluster_id", "") or "",
            outcome="refused",
            impact_grade=None,
            success_signal="n/a",
            evidence=[],
            telemetry={},
            requests=0,
            reason="field execution is not built (M8); external targets are never attacked",
        )


def select_executor(target: str, *, govern: Callable[[str], Decision] = govern,
                    lab: Executor | None = None, field: Executor | None = None) -> Executor:
    """Pick the executor for `target` by the governor's mode. `Mode.LAB` -> the lab executor; every
    other mode -> the field refusing stub (the safe default). `lab`/`field` are injectable so this
    seam can be tested without the concrete executors (which do not exist until Tasks 3/5); when a
    default is actually needed it is resolved lazily here, never imported at module top, to avoid the
    `lab_executor` <-> `executor` import cycle.
    """
    decision = govern(target)
    if decision.mode is Mode.LAB:
        if lab is None:
            from bugginbaby.lab_executor import LabExecutor  # lazy: breaks the import cycle (Task 5)
            lab = LabExecutor()
        return lab
    if field is None:
        field = FieldExecutor()  # defined in this module by Task 3; resolved at call time, not import
    return field
