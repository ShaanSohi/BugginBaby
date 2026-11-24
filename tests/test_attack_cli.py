"""Task 7: the `attack <run_id>` CLI + the Planner nudge toward mechanically-checkable signals.

Unit level: a fake store (no SQLite) and a fake executor (no real attack pair, no network) are
injected, and we assert on exit codes and the PLANNER_SYSTEM string. Nothing here touches the
model, Ollama, Docker, or the network — `attack` mirrors `confer`'s exit-code convention
(0 confirmed / 1 refuted-or-inconclusive-or-refused / 2 unknown run).
"""
import pytest

import bugginbaby.executor as exec_mod
import bugginbaby.store as store_mod
from bugginbaby import __main__ as cli
from bugginbaby.conference import EvidenceJudgment, Plan, RankedItem
from bugginbaby.executor import ExecutionResult

RUN = "20260101T000000Z-abc123"
TARGET = "http://172.30.0.10:3000/"


def _conference_report():
    """A stored conference report body as `_save_conference_report` writes it: vuln_class is None,
    with `ranked` RankedItem dumps and `plans` Plan dumps for the kept clusters."""
    judgment = EvidenceJudgment(support="yes", rebuttal_answer="answered",
                                what_would_make_it_real="the missing test", basis=["evidence line"])
    item = RankedItem(cluster_id="sqli", judgment=judgment, likelihood=0.72, proposed_likelihood=0.8,
                      impact=0.9, learning_value=0.1, reasoning="grounded")
    low = RankedItem(cluster_id="xss", judgment=judgment, likelihood=0.4, proposed_likelihood=0.4,
                     impact=0.3, learning_value=0.1, reasoning="weaker")
    plan = Plan(cluster_id="sqli", title="Prove the injection", steps=["probe", "confirm"],
                attack_pair_structure="driver+reviewer", preconditions=["lab up"],
                success_signal="a 200->500 status transition on the tampered parameter")
    plan2 = Plan(cluster_id="xss", title="Prove the reflection", steps=["probe"],
                 attack_pair_structure="two specialists", preconditions=[], success_signal="sentinel echoed")
    return {"vuln_class": None, "persona": None, "target": TARGET,
            "ranked": [item.model_dump(), low.model_dump()], "plans": [plan.model_dump(), plan2.model_dump()]}


class _FakeStore:
    def __init__(self, events, reports):
        self._events, self._reports = events, reports

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def events(self, run_id):
        return self._events

    async def reports(self, run_id):
        return self._reports


class _FakeExecutor:
    def __init__(self, outcome):
        self.outcome, self.calls = outcome, []

    async def execute(self, run_id, plan, ranked_item, *, store, max_requests=40, **kw):
        self.calls.append((run_id, plan.cluster_id, ranked_item.cluster_id))
        return ExecutionResult(run_id=run_id, cluster_id=ranked_item.cluster_id, outcome=self.outcome,
                               impact_grade="HIGH", success_signal=plan.success_signal, evidence=[],
                               telemetry={}, requests=1, reason="fake adjudication")


def _install(monkeypatch, *, events, reports, executor=None):
    store = _FakeStore(events, reports)

    class _StoreClass:
        @classmethod
        async def open(cls, data_dir):
            return store

    monkeypatch.setattr(store_mod, "Store", _StoreClass)
    if executor is not None:
        monkeypatch.setattr(exec_mod, "select_executor", lambda target, **kw: executor)
    return store, executor


# --------------------------- the Planner nudge (string) ---------------------------

def test_planner_prompt_requests_a_checkable_signal():
    """The Planner is nudged to emit a concrete, mechanically-checkable success_signal so the
    verdict code-check can adjudicate it. This pins the nudge; it changes no verdict/band logic."""
    from bugginbaby.conference import PLANNER_SYSTEM
    low = PLANNER_SYSTEM.lower()
    assert "success" in low and "signal" in low
    assert "mechanically" in low and "checkable" in low
    # the three concrete forms the nudge offers (status transition / differential / byte-or-sentinel)
    assert "status" in low
    assert "differential" in low
    assert "sentinel" in low or "byte" in low


# --------------------------- the attack CLI exit codes -----------------------------

@pytest.mark.parametrize("outcome, code, attacked", [
    ("confirmed", 0, ["sqli"]),              # a confirmed on the top cluster STOPS the ranked walk
    ("refuted", 1, ["sqli", "xss"]),         # not confirmed -> walk down the ranked, attack-worthy plans
    ("inconclusive", 1, ["sqli", "xss"]),
    ("refused", 1, ["sqli", "xss"]),
])
def test_attack_cli_exit_codes(monkeypatch, outcome, code, attacked):
    executor = _FakeExecutor(outcome)
    _install(monkeypatch, events=[{"kind": "conference_finished"}], reports=[_conference_report()],
             executor=executor)
    assert cli.main(["attack", RUN]) == code
    # Task 3: attack the attack-worthy plans in ranked order (sqli outranks xss), stopping at the first
    # confirmed; a non-confirmed top cluster no longer ends the attack.
    assert [plan_cid for _, plan_cid, _ in executor.calls] == attacked


def test_attack_unknown_run_exits_2(monkeypatch):
    executor = _FakeExecutor("confirmed")
    _install(monkeypatch, events=[], reports=[], executor=executor)
    assert cli.main(["attack", RUN]) == 2
    assert executor.calls == []   # nothing was executed for an unknown run
