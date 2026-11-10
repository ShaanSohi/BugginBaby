"""Deferred ledger #6: a 'partial' must name BOTH sides (follow-up 2026-11-08).

The plan requires a 'partial' verdict to name both the supporting side (cite
evidence, already enforced) and the missing side (what_would_make_it_real). Code
enforced only the citation, so a partial that cites evidence but leaves
what_would_make_it_real empty was honored — a spec deviation. The direction is
conservative (it only ever downgrades, never promotes), no safety impact. This
tightens it: an empty what_would_make_it_real on a 'partial' downgrades to 'no'.
"""
from bugginbaby.conference import _build_item, _ItemOut, Cluster

CLUSTER = Cluster(cluster_id="c", hypothesis="h" * 12, member_report_ids=["x.y"], vuln_class="x",
                  personas=["y"], evidence=["coupons_2013.md.bak is listed in /ftp"], rationale="r",
                  cross_persona=False)


def _io(support, wwmir):
    # basis shares '.bak' with the evidence, so the citation side always passes
    return _ItemOut(cluster_id="c", support=support, rebuttal_answer="a", what_would_make_it_real=wwmir,
                    basis=["The exposed .bak backup is sensitive"], proposed_likelihood=0.45,
                    impact=0.5, learning_value=0.3, reasoning="r" * 20)


def test_partial_with_empty_missing_test_is_downgraded():
    item = _build_item(_io("partial", ""), CLUSTER)
    assert item.judgment.support == "no", "a partial naming no missing test must downgrade to no"


def test_partial_with_whitespace_missing_test_is_downgraded():
    item = _build_item(_io("partial", "   \t "), CLUSTER)
    assert item.judgment.support == "no"


def test_partial_that_names_both_sides_survives():
    item = _build_item(_io("partial", "diff two users' orders to show cross-tenant read"), CLUSTER)
    assert item.judgment.support == "partial"


def test_yes_is_not_subject_to_the_missing_test_rule():
    # #6 scopes the both-sides rule to 'partial'; a cited 'yes' with empty wwmir stays 'yes'.
    item = _build_item(_io("yes", ""), CLUSTER)
    assert item.judgment.support == "yes"
