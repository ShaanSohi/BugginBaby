"""M4 Conference unit tests (fake-llm, seeded store). The real-model gate is in
tests/test_conference_live.py. See docs/superpowers/plans/2026-11-04-milestone-4-conference.md."""
import pytest

from bugginbaby.conference import (
    ConferenceConfig,
    Finding,
    load_conference_config,
    load_findings,
)
from bugginbaby.store import Store


@pytest.fixture
async def store(tmp_path):
    s = await Store.open(tmp_path)
    yield s
    await s.close()


async def seed(store, *reports):
    """Seed a run with ideator-shaped reports; returns run_id. Each report is a (vuln_class,
    persona, **overrides) tuple-ish dict built to match what the ideator's record_node saves."""
    run_id = await store.start_run("http://127.0.0.1:3000/")
    for r in reports:
        agent = f"{r['vuln_class']}.{r['persona']}"
        await store.save_report(run_id, agent, {"target": "http://127.0.0.1:3000/", **r})
    return run_id


def report(vuln_class, persona, *, hypothesis="h"*20, reasoning="r"*80, confidence=0.5,
           observed_evidence=("GET / 200",), affected_endpoints=("/",)):
    return {"vuln_class": vuln_class, "persona": persona, "hypothesis": hypothesis, "reasoning": reasoning,
            "confidence": confidence, "observed_evidence": list(observed_evidence),
            "affected_endpoints": list(affected_endpoints), "model": "fake", "suggested_test": "test it"}


# --- config ---------------------------------------------------------------------

@pytest.mark.parametrize("bad", [
    {"prioritizers": 0}, {"prioritizers": 5}, {"round_cap": 0}, {"consensus_repeat": 1}, {"nope": 1},
])
def test_conference_config_rejects_bad_values(bad):
    good = {"prioritizers": 3, "consensus_top_n": 3, "consensus_repeat": 2, "round_cap": 10,
            "weak_pile_keep": 3, "weak_pile_min_score": 0.25}
    with pytest.raises(ValueError):
        ConferenceConfig.model_validate({**good, **bad})


def test_conference_config_loads_from_file():
    cfg = load_conference_config()
    assert 2 <= cfg.prioritizers <= 3 and cfg.round_cap >= 1 and cfg.consensus_repeat >= 2


# --- load_findings --------------------------------------------------------------

@pytest.mark.anyio
async def test_load_findings_from_store(store):
    run_id = await seed(store,
                        report("injection", "insider", observed_evidence=["GET /api 200", "no auth header"]),
                        report("ssrf", "recon_maximalist"),
                        report("xss_client_side", "chaos_fuzzer"))
    findings = await load_findings(store, run_id)
    assert len(findings) == 3
    by_id = {f.report_id: f for f in findings}
    f = by_id["injection.insider"]
    assert f.agent == "injection.insider" and f.vuln_class == "injection" and f.persona == "insider"
    assert f.observed_evidence == ["GET /api 200", "no auth header"]
    assert f.confidence == 0.5 and f.affected_endpoints == ["/"]


@pytest.mark.anyio
async def test_load_findings_empty_run(store):
    run_id = await store.start_run("http://127.0.0.1:3000/")
    assert await load_findings(store, run_id) == []
