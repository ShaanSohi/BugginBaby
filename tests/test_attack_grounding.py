"""attack-grounding-2026-11-24 — Tasks 1 & 2: make the attack TRY HARDER on REAL targets.

Two diagnosed causes of the "gives up after 1 request" failure (run 7c8a0b), neither of which is the
confirm bar:
  * Task 1 — the DRIVER attacked a HALLUCINATED endpoint (/api/protected-resource -> 500) because the
    finding's real observed_evidence was never given to it. These tests pin that the driver prompt now
    carries the REAL endpoints + statuses recon actually saw.
  * Task 2 — a single uninformative response (reviewer 'inconclusive') terminated the whole loop. These
    tests pin that the loop now EXPLORES while budget remains, reserving a terminal 'inconclusive' for
    GENUINE exhaustion (the driver yielding, or the request cap) — while the CONFIRM BAR is untouched
    (a genuine grounded success still confirms; an ungrounded/errored response still never confirms).

Reuses the fake-llm / recording-client doubles from test_lab_executor (no model, no socket, no lab).
"""
import pytest

from bugginbaby.lab_executor import LabExecutor
from tests.test_lab_executor import (
    TARGET, Fake, FakeStore, a_plan, drive, make_factory, resp, review, run, run_item,
)

pytestmark = pytest.mark.anyio


# --- doubles that carry real recon evidence / capture the driver prompt ----------

class CapturingFake(Fake):
    """A scripted Fake that also remembers the `user` prompt passed on each role call."""
    def __init__(self, **by_role):
        super().__init__(**by_role)
        self.prompts: dict[str, list[str]] = {k: [] for k in by_role}

    def __call__(self, role, system, user, schema):
        self.prompts.setdefault(role, []).append(user)
        return super().__call__(role, system, user, schema)


class GroundedStore(FakeStore):
    """A store whose single finding carries the real observed_evidence + affected_endpoints recon writes."""
    def __init__(self, *, vuln_class="broken_access_control", evidence=(), endpoints=()):
        super().__init__(TARGET)
        self._vuln_class = vuln_class
        self._evidence = list(evidence)
        self._endpoints = list(endpoints)

    async def reports(self, run_id):
        return [{"target": self._target, "vuln_class": self._vuln_class, "persona": "insider",
                 "observed_evidence": self._evidence, "affected_endpoints": self._endpoints}]


# ======================= Task 1 — ground the driver ==============================

def test_evidence_for_cluster_matches_by_vuln_class_and_falls_back():
    """The grounding is scoped to the attacked cluster by vuln_class (a `_N` disambiguation suffix is
    stripped), and falls back to ALL recon evidence when nothing matches — so it is NEVER empty when
    recon found anything."""
    from bugginbaby.lab_executor import _evidence_for_cluster
    reports = [
        {"vuln_class": "broken_access_control", "observed_evidence": ["bac ev"], "affected_endpoints": ["/bac"]},
        {"vuln_class": "injection", "observed_evidence": ["sqli ev"], "affected_endpoints": ["/sqli"]},
        {"target": TARGET},   # a non-ideator report (no vuln_class) is ignored
    ]
    assert _evidence_for_cluster("broken_access_control", reports) == (["/bac"], ["bac ev"])
    assert _evidence_for_cluster("broken_access_control_2", reports) == (["/bac"], ["bac ev"])  # suffix stripped
    eps, ev = _evidence_for_cluster("nomatch", reports)                                          # no match -> all
    assert set(eps) == {"/bac", "/sqli"} and set(ev) == {"bac ev", "sqli ev"}


async def test_driver_prompt_is_grounded_in_real_observed_endpoints():
    """Task 1: the DRIVER's prompt carries the finding's REAL endpoints + observed evidence, so it can
    attack a real surface instead of inventing /api/protected-resource."""
    store = GroundedStore(
        evidence=["GET /api/BasketItems/1 returned 401", "GET /api/Products returned 200"],
        endpoints=["/api/BasketItems/{id}", "/api/Products"])
    llm = CapturingFake(
        attack_pair=[drive(path="/api/BasketItems/2")],
        attack_reviewer=[review("confirmed", impact_grade="high", basis=["BasketItems leaked"])])
    factory, _ = make_factory([resp(200, "another user's BasketItems leaked")])
    await LabExecutor().execute("run1", a_plan(), run_item(), store=store,
                                client_factory=factory, llm=llm, max_requests=5)
    driver_prompt = llm.prompts["attack_pair"][0]
    assert "/api/BasketItems/{id}" in driver_prompt and "/api/Products" in driver_prompt
    assert "GET /api/BasketItems/1 returned 401" in driver_prompt


# ======================= Task 2 — explore, don't bail ============================

async def test_single_inconclusive_does_not_end_the_run_while_budget_remains():
    """Task 2 (the core bug): one uninformative response (reviewer 'inconclusive' on a 500) no longer
    terminates the attack — the loop keeps working the driver's next grounded approach. Old code sent
    exactly ONE request and stopped; now it reaches the second surface before the driver yields."""
    llm = Fake(attack_pair=[drive(path="/a"), drive(path="/b"), drive(done=True)],
               attack_reviewer=[review("inconclusive")])
    result, client = await run(llm, [resp(500, "unexpected path")], max_requests=5)
    assert [u for _, u in client.sent] == ["http://172.30.0.10:3000/a", "http://172.30.0.10:3000/b"]
    assert result.requests == 2                    # kept going past the first 500 (old code: 1)
    assert result.outcome == "inconclusive"        # terminal only when the driver GENUINELY yielded


async def test_inconclusive_explores_to_the_cap_backstop():
    """Task 2: with the driver never yielding and the reviewer always 'inconclusive', the run no longer
    bails at request 1 — it explores NEW surfaces up to the request-cap backstop, then terminates
    inconclusive. (Distinct paths: dedup collapses a driver that only repeats one path.)"""
    llm = Fake(attack_pair=[drive(path="/a"), drive(path="/b"), drive(path="/c"), drive(path="/d"), drive(path="/e")],
               attack_reviewer=[review("inconclusive")])
    result, _ = await run(llm, [resp(500, "nope")], max_requests=4)
    assert result.requests == 4 and result.outcome == "inconclusive"


async def test_persists_through_dead_ends_then_earns_a_confirmed():
    """Task 2 + bar intact: two uninformative responses then a genuine grounded success still CONFIRMS —
    the win is EARNED by persisting, not made easier."""
    llm = Fake(attack_pair=[drive(path="/a"), drive(path="/b"), drive(path="/rest/admin")],
               attack_reviewer=[review("inconclusive"), review("inconclusive"),
                                review("confirmed", impact_grade="high", basis=["admin SECRET token leaked"])])
    result, _ = await run(llm, [resp(404, "nope"), resp(500, "err"), resp(200, "admin: SECRET token leaked")],
                          max_requests=10)
    assert result.outcome == "confirmed"
    assert result.requests == 3                    # had to work through two dead ends to earn it


async def test_errored_confirmed_never_stands_confirm_bar_intact():
    """Bar intact: an errored response can never become a CONFIRMED (no body to stand on); it is explored
    past and the run ends inconclusive at exhaustion — the confirm bar is unchanged by Task 2."""
    llm = Fake(attack_pair=[drive(path="/a"), drive(done=True)],
               attack_reviewer=[review("confirmed", impact_grade="critical", basis=["admin leaked"])])
    result, _ = await run(llm, [resp(None, "", error="ConnectError: refused")], max_requests=5)
    assert result.outcome == "inconclusive"


async def test_ungrounded_confirmed_never_stands_across_the_loop():
    """Bar intact: a 'confirmed' whose basis shares no real token with any captured body stays ungrounded
    every turn — it never confirms, and the run ends inconclusive at exhaustion (not a shaky confirm)."""
    llm = Fake(attack_pair=[drive(path="/a"), drive(done=True)],
               attack_reviewer=[review("confirmed", impact_grade="high", basis=["admin password dumped"])])
    result, _ = await run(llm, [resp(200, "nothing to see here")], max_requests=5)
    assert result.outcome == "inconclusive"
