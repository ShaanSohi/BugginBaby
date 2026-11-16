"""Adversarial hardening of the Conference keystone (hardening 2026-11-05).

clamp_likelihood is THE load-bearing safety primitive: its docstring promises
support="no" can never exceed 0.15 "whatever the model proposed". It is public
and directly tested, so its guarantee must hold on its own, not only because a
caller validated the input first. A non-finite proposal (NaN) must not escape
the band. (The _ItemOut schema already rejects NaN end-to-end, so this is
defense-in-depth on the keystone, not a live model exploit — see the schema
test below, which is the primary defense and is expected to stay green.)
"""
import math

import pytest

from bugginbaby.conference import clamp_likelihood, _BANDS


@pytest.mark.parametrize("support,lo,hi", [("no", 0.0, 0.15), ("partial", 0.30, 0.59), ("yes", 0.60, 0.90)])
@pytest.mark.parametrize("cross", [True, False])
def test_clamp_never_escapes_band_on_nan(support, lo, hi, cross):
    v = clamp_likelihood(support, float("nan"), cross)
    assert not math.isnan(v), f"NaN proposal produced NaN likelihood for support={support}"
    assert lo <= v <= hi, f"NaN proposal escaped the {support} band: {v}"


@pytest.mark.parametrize("support,hi", [("no", 0.15), ("partial", 0.59), ("yes", 0.90)])
def test_clamp_floor_holds_against_extremes(support, hi):
    # +inf and absurd positives clamp to the band ceiling; -inf and negatives to the floor.
    assert clamp_likelihood(support, float("inf"), True) <= hi
    assert clamp_likelihood(support, float("inf"), False) <= hi
    assert clamp_likelihood(support, float("-inf"), True) >= _BANDS[support][0]
    assert clamp_likelihood(support, 10.0, True) <= hi
    assert clamp_likelihood(support, -10.0, False) >= _BANDS[support][0]


@pytest.mark.parametrize("cross", [True, False])
def test_clamp_unknown_support_fails_closed_to_no_band(cross):
    """M3: an unknown/malformed support verdict must fail CLOSED to the most conservative band
    (<= 0.15) rather than raise KeyError — and convergence must not lift it either."""
    v = clamp_likelihood("maybe", 0.9, cross)
    assert 0.0 <= v <= 0.15


@pytest.mark.parametrize("support,lo,hi", [("no", 0.0, 0.15), ("partial", 0.30, 0.59), ("yes", 0.60, 0.90)])
@pytest.mark.parametrize("bad", [None, float("nan"), float("inf"), float("-inf")])
def test_clamp_none_and_nonfinite_floor_to_band_low(support, lo, hi, bad):
    """M3: None / NaN / ±inf are non-finite garbage — they must floor to the band's low end and
    never crash, never escape the band, never produce a value above the floor-plus-convergence."""
    v = clamp_likelihood(support, bad, cross_persona=False)
    assert v == lo


def test_convergence_bonus_never_rewards_a_no():
    """L2: a falsified claim ('no') earns NO cross-persona bonus — agreement cannot push it up its
    own band. Strictly lowers (0.05 stays 0.05, was promoted to the 0.15 ceiling by the bonus)."""
    assert clamp_likelihood("no", 0.05, cross_persona=True) == clamp_likelihood("no", 0.05, cross_persona=False)


def test_item_schema_rejects_nonfinite_as_primary_defense():
    """The real path's first line of defense: the model output schema must reject
    NaN / inf before they could ever reach clamp_likelihood."""
    from bugginbaby.conference import _ItemOut
    from pydantic import ValidationError
    base = dict(cluster_id="c", support="no", rebuttal_answer="", what_would_make_it_real="",
                basis=[], impact=0.5, learning_value=0.5, reasoning="r")
    for bad in (float("nan"), float("inf"), float("-inf"), 1.5, -0.1):
        with pytest.raises(ValidationError):
            _ItemOut(proposed_likelihood=bad, **base)


# --- clusterer completeness: nothing may vanish before the panel ----------------
# Import the shared scripted-llm helpers from the main conference test module.
from tests.test_conference import Fake, finding, clusters_out  # noqa: E402
from bugginbaby.conference import cluster_findings  # noqa: E402


def _coverage(clusters):
    return {m for c in clusters for m in c.member_report_ids}


@pytest.mark.anyio
async def test_empty_findings_yield_no_clusters_and_do_not_crash():
    assert await cluster_findings([], llm=Fake(clusterer=clusters_out())) == []


@pytest.mark.anyio
@pytest.mark.parametrize("scripted", [
    clusters_out(),                                                          # clusterer merges nothing
    clusters_out(("c1", ["ghost.one", "ghost.two"], "injection")),          # all member ids hallucinated
    clusters_out(("c1", ["broken_access_control.insider"], "broken_access_control")),  # covers only one
    clusters_out(("c1", ["injection.a"], "injection"), ("c2", ["injection.b"], "injection")),  # dup vuln_class slug
])
async def test_no_finding_is_ever_silently_dropped(scripted):
    findings = [finding("broken_access_control", "insider"), finding("injection", "a"),
                finding("injection", "b", evidence=()), finding("ssrf", "c")]
    clusters = await cluster_findings(findings, llm=Fake(clusterer=scripted))
    assert _coverage(clusters) == {f.report_id for f in findings}, "a finding vanished before the panel"
    ids = [c.cluster_id for c in clusters]
    assert len(ids) == len(set(ids)), f"duplicate cluster ids break id-coverage: {ids}"

