"""attack-grounding-2026-11-24 — Task 3: work the RANKED PLAN, not just top-1.

A thin orchestration around the UNCHANGED executor loop: attack the attack-worthy (support != "no")
ranked clusters in ranked order, within ONE SHARED request budget, stopping at the FIRST genuine
confirmed — so the attack can reach the 2nd-ranked finding (e.g. broken_access_control, which already
has the responses_differ/_corroborate IDOR confirm machinery) instead of only ever trying the hardest
top finding. The executor loop itself is not touched here; this only decides WHICH plans it runs and
with how much of the shared budget.
"""
import pytest

from bugginbaby.conference import EvidenceJudgment, Plan, RankedItem
from bugginbaby.executor import ExecutionResult
from bugginbaby.lab_executor import attack_ranked_plans

pytestmark = pytest.mark.anyio


def item(cid, *, support="partial", likelihood=0.5, impact=0.6):
    j = EvidenceJudgment(support=support, rebuttal_answer="a", what_would_make_it_real="b", basis=["ev"])
    return RankedItem(cluster_id=cid, judgment=j, likelihood=likelihood, proposed_likelihood=likelihood,
                      impact=impact, learning_value=0.0, reasoning="r")


def plan(cid):
    return Plan(cluster_id=cid, title=f"plan {cid}", steps=["s"], attack_pair_structure="driver+reviewer",
                preconditions=[], success_signal="sig")


class FakeExec:
    """Records each (cluster_id, max_requests) it is asked to run; returns a scripted outcome+requests."""
    def __init__(self, by_cluster):
        self.by_cluster = by_cluster               # cluster_id -> (outcome, requests)
        self.calls = []                            # (cluster_id, max_requests)

    async def execute(self, run_id, plan, ranked_item, *, store, max_requests=40, **kw):
        outcome, requests = self.by_cluster.get(ranked_item.cluster_id, ("inconclusive", 1))
        self.calls.append((ranked_item.cluster_id, max_requests))
        return ExecutionResult(run_id=run_id, cluster_id=ranked_item.cluster_id, outcome=outcome,
                               impact_grade=None, success_signal=plan.success_signal, evidence=[],
                               telemetry={}, requests=requests, reason="fake")


async def _run(ranked, by_cluster, *, total_budget=40, plans=None):
    ex = FakeExec(by_cluster)
    plans = plans or {i.cluster_id: plan(i.cluster_id) for i in ranked}
    result = await attack_ranked_plans("run1", ranked, plans, store=None, executor=ex, total_budget=total_budget)
    return result, ex


# A outranks B outranks C by score (likelihood x impact).
A = item("a", likelihood=0.59, impact=0.6)   # score 0.354
B = item("b", likelihood=0.59, impact=0.3)   # score 0.177
C = item("c", likelihood=0.59, impact=0.2)   # score 0.118


async def test_stops_at_the_first_confirmed():
    result, ex = await _run([A, B], {"a": ("confirmed", 2), "b": ("inconclusive", 1)})
    assert result.outcome == "confirmed" and result.cluster_id == "a"
    assert [c for c, _ in ex.calls] == ["a"]           # B never attacked once A confirmed


async def test_proceeds_in_ranked_order_until_a_confirmed():
    result, ex = await _run([B, A], {"a": ("inconclusive", 1), "b": ("confirmed", 1)})
    # ordered by score: A (0.354) before B (0.177); A inconclusive -> fall through to B, which confirms
    assert [c for c, _ in ex.calls] == ["a", "b"]
    assert result.outcome == "confirmed" and result.cluster_id == "b"


async def test_one_shared_request_budget_across_clusters():
    _, ex = await _run([A, B], {"a": ("inconclusive", 3), "b": ("inconclusive", 2)}, total_budget=10)
    assert ex.calls == [("a", 10), ("b", 7)]           # B gets the budget A did not spend (10 - 3)


async def test_budget_exhaustion_stops_further_clusters():
    _, ex = await _run([A, B], {"a": ("inconclusive", 10), "b": ("inconclusive", 1)}, total_budget=10)
    assert [c for c, _ in ex.calls] == ["a"]           # A spent the whole budget -> B is not attacked


async def test_skips_non_attack_worthy_support_no():
    no = item("a", support="no", likelihood=0.1, impact=0.9)     # highest score but 'no' -> not worth attacking
    worthy = item("b", support="partial", likelihood=0.59, impact=0.3)
    result, ex = await _run([no, worthy], {"a": ("confirmed", 1), "b": ("inconclusive", 1)})
    assert [c for c, _ in ex.calls] == ["b"]           # the 'no' cluster is skipped entirely
    assert result.cluster_id == "b"


async def test_falls_back_to_top_when_none_are_attack_worthy():
    n1 = item("a", support="no", likelihood=0.1, impact=0.9)     # score 0.09, top
    n2 = item("b", support="no", likelihood=0.1, impact=0.5)
    _, ex = await _run([n2, n1], {"a": ("inconclusive", 1), "b": ("inconclusive", 1)})
    assert [c for c, _ in ex.calls] == ["a"]           # nothing worthy -> attack only the single top (old behavior)


async def test_returns_last_result_when_none_confirmed():
    result, ex = await _run([A, B], {"a": ("inconclusive", 1), "b": ("refuted", 1)})
    assert [c for c, _ in ex.calls] == ["a", "b"]
    assert result.outcome == "refuted" and result.cluster_id == "b"   # the last one attacked
