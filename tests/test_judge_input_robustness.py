"""Phase-1 harden (held branch judge-input-robustness-2026-12-17).

The evidence-snippet sanitize (merged in Lever A) fixed ONE path to the 3B judges: a probe's
response snippet. But two model-authored inputs still reach the clusterer/falsifier/prioritizer
verbatim (conference.py _findings_brief / _cluster_brief read a cluster's hypothesis + evidence):

  1. honest_evidence's FALLBACK evidence — when no cited endpoint matches a probe, it returned the
     model's raw observed_evidence unchanged, so raw-JSON noise there bypassed the sanitize and could
     still drive the 3B into a token-repeat loop.
  2. the hypothesis string — never bounded, so a pathological repeated-token claim is unbounded input.

These harden the SOURCE (ideator output), never the conference or the confirm bar. Nothing about which
findings pass changes — only that degenerate model text can no longer DoS the judge.
"""
import re

import pytest

from bugginbaby.ideator import Hypothesis, honest_evidence
from bugginbaby.recon import Observation, sanitize_evidence


def _hyp(hypothesis, endpoints, evidence):
    return Hypothesis(observed_evidence=evidence, reasoning="r" * 80, hypothesis=hypothesis,
                      affected_endpoints=endpoints, suggested_test="probe it then compare", confidence=0.6)


def _obs():
    return Observation(target_url="http://t/", probed=[
        {"path": "/products", "status": 200, "ctype": "application/json", "bytes": 10, "snippet": "ok"}])


def test_sanitize_evidence_strips_json_noise_and_bounds_length():
    """The shared sanitizer: structured punctuation gone, degenerate runs collapsed, length bounded."""
    out = sanitize_evidence('{"status":"success","data":[{"id":1},{"id":2},{"id":3},{"id":4}]}', 80)
    assert "{" not in out and '"' not in out and "[" not in out
    assert len(out) <= 80


def test_honest_evidence_fallback_is_sanitized_not_raw_model_text():
    """FALLBACK path (no cited endpoint matches a probe): the model's raw observed_evidence must be
    sanitized before it reaches the saved report the 3B judges read — not passed through verbatim."""
    noise = '{"status":"success","data":[{"id":1},{"id":2},{"id":3},{"id":4},{"id":5},{"id":6}]}'
    hyp = _hyp("Products list may leak internal fields.", ["/nowhere-nothing-matches"], [noise])
    out = honest_evidence(hyp, _obs())
    assert out.observed_evidence                              # finding still KEPT (not dropped)
    assert all("{" not in e and '"' not in e for e in out.observed_evidence)   # no raw JSON reaches the judge
    assert all(len(e) <= 120 for e in out.observed_evidence)                   # bounded


def test_honest_evidence_bounds_a_pathological_hypothesis():
    """A hypothesis with a long degenerate run is bounded + its run collapsed, so it cannot drive the
    prioritizer into a token-repeat loop — while the real words of the claim survive."""
    claim = "The endpoint " + ("A" * 600) + " exposes internal configuration data."
    hyp = _hyp(claim, ["/products"], ["GET /products -> 200"])
    out = honest_evidence(hyp, _obs())
    assert len(out.hypothesis) <= 400                        # bounded
    assert not re.search(r"(.)\1{3,}", out.hypothesis)       # no 4+ char run survives
    assert "exposes internal configuration" in out.hypothesis  # substance preserved
