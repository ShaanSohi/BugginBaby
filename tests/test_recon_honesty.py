"""Lever A — recon honesty + coverage (held branch recon-honesty-2026-12-16).

The pipeline wasn't failing; it was fed junk: recon recorded bare endpoint paths with the HTTP
status stripped, then asserted "unauthorized access" off endpoints that actually returned 401.
These tests pin the fix at the SOURCE (recon's evidence), never the conference or the confirm bar:
  - a 401-only access claim is demoted, never a broken-access finding;
  - a genuine unauth 200 on a sensitive path yields a grounded, status-tagged finding;
  - observed_evidence carries method + status (+ tag) all the way into the saved report;
  - recon probes a sensitive seed set so a confirmable 200 surface can be found at all.
"""
import httpx
import pytest

from bugginbaby.ideator import Hypothesis, claims_unauth_access, honest_evidence
from bugginbaby.recon import observe
from tests.test_ideator import run, store  # noqa: F401  (store fixture)
from tests.test_recon import TARGET, make

pytestmark = pytest.mark.anyio


def _hyp(hypothesis, endpoints, evidence):
    return Hypothesis(observed_evidence=evidence, reasoning="r" * 80, hypothesis=hypothesis,
                      affected_endpoints=endpoints, suggested_test="probe it then compare", confidence=0.6)


# --------------------------- the honesty grounding check ---------------------------

def test_claims_unauth_access_predicate_both_ways():
    assert claims_unauth_access("Sensitive data is exposed without authentication at /ftp")
    assert claims_unauth_access("Broken access control lets any user read /api/Users")
    assert not claims_unauth_access("The server advertises X-Powered-By: Express")


async def test_401_only_access_claim_is_demoted_not_a_broken_access_finding():
    """A claim of unauthorized access whose cited endpoint actually returned 401 (auth ENFORCED)
    must not stand as a broken-access finding — it is demoted, with truthful 401 evidence."""
    obs = await observe(TARGET, make()[0])                       # /api/Users/ -> 401 in the fixture
    junk = _hyp("Broken access control: /api/Users is readable without authentication (unauthorized access).",
                ["/api/Users/"], ["/api/Users"])
    out = honest_evidence(junk, obs)
    assert "no unauthenticated access demonstrated" in out.hypothesis.lower()   # demoted
    assert any("401" in e for e in out.observed_evidence)                       # truthful status kept
    assert not claims_unauth_access(out.hypothesis)                            # the over-claim is gone


async def test_unauth_200_sensitive_is_kept_and_status_tagged():
    """A genuine unauthenticated 200 on a sensitive path (the /ftp directory listing) is a real
    differential: the finding is KEPT and its evidence carries method + status."""
    obs = await observe(TARGET, make()[0])                       # /ftp -> 200 dir listing in the fixture
    real = _hyp("Sensitive files are exposed without authentication at /ftp (directory listing).",
                ["/ftp"], ["/ftp"])
    out = honest_evidence(real, obs)
    assert "no unauthenticated access demonstrated" not in out.hypothesis.lower()   # NOT demoted
    assert any(e.lower().startswith("get /ftp -> 200") for e in out.observed_evidence)


async def test_honest_evidence_reaches_the_saved_report(store):  # noqa: F811
    """record_node applies the honesty check, so the stored report body the conference + driver read
    carries status-tagged evidence — not the model's bare paths."""
    import frontmatter

    def llm(role, system, user, schema):
        from bugginbaby.llm import CallStats
        hyp = _hyp("Sensitive files are exposed without authentication at /ftp.", ["/ftp"], ["/ftp dir"])
        return hyp, CallStats(role, "ollama", "fake-model", 12.0, 100, 50, 1, 9.0, 3.0)
    path, _, _ = await run(store, llm=llm)
    run_id = frontmatter.load(path)["run_id"]
    body = (await store.reports(run_id))[-1]
    assert any(str(e).lower().startswith("get /ftp -> 200") for e in body["observed_evidence"])


# --------------------------- recon coverage: seed probing + schema ---------------------------

async def test_recon_probes_sensitive_seed_paths_even_if_unreferenced():
    """Content discovery: recon probes a sensitive seed set even when the SPA never references it,
    so a genuine unauth surface (here /metrics) can be found at all."""
    client, rec, _ = make({"/metrics": lambda: httpx.Response(200, text="process_cpu_seconds_total 1.0")})
    obs = await observe(TARGET, client)
    probed = {p["path"]: p["status"] for p in obs.probed}
    assert probed.get("/metrics") == 200
    assert "/metrics" not in obs.api_paths                       # it was NOT referenced anywhere


async def test_probed_entries_carry_content_type_and_size():
    obs = await observe(TARGET, make()[0])
    ftp = next(p for p in obs.probed if p["path"] == "/ftp")
    assert ftp["ctype"] and ftp["bytes"] > 0          # content-type + size recorded, not just the path


def test_evidence_line_is_short_and_sanitized_for_3b_judges():
    """Raw JSON/brace fragments in evidence tripped the 3B prioritizer into a token-repeat loop
    (the conference judges read every evidence line verbatim). The status-tagged line stays truthful
    but short and free of structured-punctuation noise."""
    from bugginbaby.recon import evidence_line
    p = {"path": "/api/Challenges", "status": 200, "ctype": "application/json", "bytes": 67755,
         "snippet": '{"status":"success","data":[{"id":1},{"id":2},{"id":3},{"id":4},{"id":5}]}'}
    line = evidence_line(p)
    assert line.startswith("GET /api/Challenges -> 200 application/json")   # truthful status + type kept
    assert "{" not in line and '"' not in line                              # no JSON punctuation noise
    assert len(line) <= 120                                                 # bounded


def test_driver_prompt_prefers_200_surfaces_over_401_walls():
    """TASK 3: observed_evidence now carries status, so the driver is steered to attack the 200 surfaces
    (real exposure) rather than keep hammering a 401/403 auth wall. Driver prompt only — the confirm bar
    (_corroborate / cites_real_evidence / adjudicate) stays byte-untouched."""
    from bugginbaby.lab_executor import _DRIVER_SYSTEM
    low = _DRIVER_SYSTEM.lower()
    assert "200" in low and "401" in low
    assert "wall" in low or "do not keep" in low or "re-hammer" in low


async def test_summary_presents_status_tagged_evidence():
    """The observation the model reads shows each probe as 'GET <path> -> <status>', so a truthful
    status is right there to cite — not a bare path with the status stripped off."""
    summary = (await observe(TARGET, make()[0])).summary()
    assert "GET /ftp -> 200" in summary
    assert "GET /api/Users/ -> 401" in summary


async def test_spa_shell_200_claim_is_demoted_even_though_it_returned_200():
    """SPA-shell oracle tightens Lever A: a sensitive path that returns 200 but only ECHOES the app
    shell (the same index.html served for any unknown route) is NOT a real unauthenticated exposure.
    An access claim resting only on such a shell-200 is demoted, exactly like a 401-only claim."""
    from tests.test_recon import INDEX
    client, _, _ = make({"/metrics": lambda: httpx.Response(200, text=INDEX)})   # unknown route echoes the shell
    obs = await observe(TARGET, client)
    assert next(p for p in obs.probed if p["path"] == "/metrics").get("shell") is True
    hyp = _hyp("The /metrics endpoint exposes sensitive data without authentication (unauthorized access).",
               ["/metrics"], ["GET /metrics -> 200"])
    out = honest_evidence(hyp, obs)
    assert "No unauthenticated access demonstrated" in out.hypothesis
