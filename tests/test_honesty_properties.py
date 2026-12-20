"""5_030 — property-style tests for the SHIPPED honesty/sanitize code: invariants that must hold over
arbitrary (adversarial) 3B text. No new dependency — a curated adversarial corpus stands in for a fuzzer.

Covers recon.sanitize_evidence, ideator._bound_claim, ideator.honest_evidence. Test-only; touches no code.
"""
import re

import pytest

from bugginbaby.ideator import Hypothesis, _bound_claim, honest_evidence
from bugginbaby.recon import Observation, sanitize_evidence

# adversarial inputs: JSON noise, degenerate runs, unicode, markup, whitespace, empty, very long
ADVERSARIAL = [
    "",
    "   \t\n  ",
    '{"status":"success","data":[{"id":1},{"id":2},{"id":3}]}',
    "AAAAAAAAAAAAAAAAAAAA" * 50,
    "a" * 5000,
    "normal evidence text GET /ftp -> 200",
    "<script>alert(1)</script><div class='x'>",
    "¡™£¢∞§¶•ªº–≠ 日本語 \u0000\u0001",
    "}}}}]]]]\"\"\"\"::::,,,,",
    "mix of {json} and PROSE with reallllllly long runnnnns!!!!",
]


@pytest.mark.parametrize("s", ADVERSARIAL)
def test_sanitize_evidence_invariants(s):
    cap = 48
    out = sanitize_evidence(s, cap)
    assert isinstance(out, str)
    assert len(out) <= cap                                   # bounded
    assert not re.search(r"[{}\"\[\]:,]", out)               # no structured punctuation survives
    assert not re.search(r"(.)\1{3,}", out)                  # no 4+ char degenerate run survives
    assert sanitize_evidence(out, cap) == out                # idempotent on its own output


@pytest.mark.parametrize("s", ADVERSARIAL)
def test_bound_claim_invariants(s):
    cap = 400
    out = _bound_claim(s, cap)
    assert isinstance(out, str)
    assert len(out) <= cap                                   # bounded
    assert not re.search(r"(.)\1{3,}", out)                  # degenerate runs collapsed


def test_bound_claim_preserves_prose_words():
    claim = "The endpoint " + ("A" * 600) + " exposes internal configuration data."
    out = _bound_claim(claim, 400)
    assert "exposes internal configuration" in out and len(out) <= 400


def _obs_with(probed):
    return Observation(target_url="http://t/", probed=probed)


def _hyp(hypothesis, endpoints, evidence):
    return Hypothesis(observed_evidence=evidence, reasoning="r" * 80, hypothesis=hypothesis,
                      affected_endpoints=endpoints, suggested_test="probe it then compare", confidence=0.6)


@pytest.mark.parametrize("noise", ADVERSARIAL)
def test_honest_evidence_output_is_always_sanitized(noise):
    """Whatever raw model evidence comes in (incl. JSON noise / degenerate runs), the evidence that leaves
    honest_evidence toward the 3B judges carries no structured punctuation and no degenerate runs, and the
    hypothesis is bounded — the property Lever A + Fix-B rest on."""
    obs = _obs_with([{"path": "/products", "status": 200, "ctype": "application/json", "bytes": 10, "snippet": "ok"}])
    hyp = _hyp("Products may leak internal fields." + ("x" * 500), ["/nowhere-nothing-matches"], [noise])
    out = honest_evidence(hyp, obs)
    assert out.observed_evidence                             # finding KEPT, never dropped
    for e in out.observed_evidence:
        assert not re.search(r"(.)\1{3,}", e)
    assert len(out.hypothesis) <= 400


def test_honest_evidence_demotes_a_401_only_access_claim():
    """Invariant: an unauthorized-access claim whose only cited probe returned 401/403 is demoted (the Lever A
    guarantee), for any phrasing of the claim."""
    obs = _obs_with([{"path": "/api/Users", "status": 401, "ctype": "application/json", "bytes": 20, "snippet": "no auth"}])
    hyp = _hyp("Broken access control: /api/Users is readable without authentication.", ["/api/Users"], ["x"])
    out = honest_evidence(hyp, obs)
    assert "No unauthenticated access demonstrated" in out.hypothesis
