"""Budget / resource extremes (long-run Phase 3, test 6).

The attack loop must reach a correct terminal verdict and never crash or runaway at the edges: a 1-request
budget, a huge budget (bounded by the attempts backstop even when the driver repeats), and a huge basis
through cites_real_evidence. Reuses the recording harness (scripted model, no network).
"""
import pytest

from bugginbaby.store import Store
from tests.test_lab_executor_recording import Fake, drive, resp, review, seed_and_run

pytestmark = pytest.mark.anyio


async def test_one_request_budget_terminates_inconclusive(tmp_path):
    store = await Store.open(tmp_path)
    try:
        llm = Fake(attack_pair=[drive(path="/x")], attack_reviewer=[review("continue")])
        _run, result, _c = await seed_and_run(store, llm, [resp(200, "nothing here")], max_requests=1)
        assert result.outcome == "inconclusive" and result.requests == 1   # exactly one send, then the cap
    finally:
        await store.close()


async def test_one_request_budget_can_still_confirm(tmp_path):
    store = await Store.open(tmp_path)
    try:
        llm = Fake(attack_pair=[drive(path="/rest/admin")],
                   attack_reviewer=[review("confirmed", impact_grade="high", basis=["admin SECRET data"])])
        _run, result, _c = await seed_and_run(store, llm, [resp(200, "admin: SECRET data leaked")], max_requests=1)
        assert result.outcome == "confirmed"                                # a real confirm fits in a 1-budget
    finally:
        await store.close()


async def test_huge_budget_is_bounded_by_the_attempts_backstop(tmp_path):
    store = await Store.open(tmp_path)
    try:
        # the driver repeats ONE path forever; dedup means a single real send, and the attempts backstop
        # bounds the loop so a huge budget terminates (never hangs / runs away).
        llm = Fake(attack_pair=[drive(path="/same")], attack_reviewer=[review("continue")])
        _run, result, _c = await seed_and_run(store, llm, [resp(200, "x")], max_requests=500)
        assert result.outcome == "inconclusive"
        assert result.requests == 1                                         # only the first send is real
    finally:
        await store.close()


async def test_huge_basis_confirm_does_not_crash(tmp_path):
    store = await Store.open(tmp_path)
    try:
        basis = [f"tok{i}" for i in range(5000)] + ["SECRET"]               # 5001-item basis
        llm = Fake(attack_pair=[drive(path="/rest/admin")],
                   attack_reviewer=[review("confirmed", impact_grade="high", basis=basis)])
        _run, result, _c = await seed_and_run(store, llm, [resp(200, "admin SECRET leak")], max_requests=1)
        assert result.outcome in ("confirmed", "inconclusive")              # handled, no crash / perf cliff
    finally:
        await store.close()
