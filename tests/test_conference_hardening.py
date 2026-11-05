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
