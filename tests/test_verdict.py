"""Task 4: the three-valued, evidence-grounded verdict (DESIGN §M5, Decision 3).

The recurring hazard is 7B-model overconfidence: a FALSE "confirmed" poisons the future eval
set worse than a miss. So the verdict is CONSERVATIVE and three-valued — CONFIRMED / REFUTED /
INCONCLUSIVE — and INCONCLUSIVE (precondition unmet, network/target error, cap reached, blocked)
is NEVER conflated with REFUTED. Where the plan's success_signal is mechanically checkable, a
code-check adjudicates (a real differential, a status transition, a sentinel match); the reviewer
agent's "confirmed" is believed only to the extent code corroborates it:

  * reviewer "confirmed" CONTRADICTED by a code-check -> "inconclusive" (prefer inconclusive over a
    shaky confirmed);
  * reviewer "confirmed" with NO code-check available -> stays "confirmed", low_confidence=True;
  * reviewer "confirmed" corroborated by a code-check -> "confirmed", low_confidence=False;
  * reviewer "inconclusive"/"refuted" is never upgraded.

This is a PURE module: the tests build LabResponse records by hand, never touch the network.
"""
from bugginbaby.labclient import LabResponse
from bugginbaby.verdict import (
    adjudicate,
    contains_sentinel,
    responses_differ,
    status_transition,
)


def _resp(*, status=200, body="", headers=None, error=None):
    return LabResponse(
        target_url="http://lab/object/1",
        endpoint="http://127.0.0.1:18080/object/1",
        status=status,
        headers=headers or {},
        body=body,
        truncated=False,
        elapsed_ms=1.0,
        error=error,
    )


# --- responses_differ: the IDOR primitive (my object vs another user's object) -----------

def test_responses_differ_true_on_material_difference():
    mine = _resp(status=200, body='{"id": 1, "owner": "me"}')
    theirs = _resp(status=200, body='{"id": 2, "owner": "victim"}')
    assert responses_differ(mine, theirs) is True


def test_responses_differ_true_on_status_difference():
    assert responses_differ(_resp(status=200, body="x"), _resp(status=403, body="x")) is True


def test_responses_differ_false_on_identical():
    a = _resp(status=200, body='{"id": 1}')
    b = _resp(status=200, body='{"id": 1}')
    assert responses_differ(a, b) is False


# --- status_transition: a 401 -> 200 (auth bypassed) is the signal ------------------------

def test_status_transition_401_to_200_true():
    assert status_transition(401, 200, from_=401, to=200) is True


def test_status_transition_wrong_transition_false():
    assert status_transition(200, 200, from_=401, to=200) is False
    assert status_transition(401, 403, from_=401, to=200) is False


def test_status_transition_none_is_not_a_transition():
    assert status_transition(None, 200, from_=401, to=200) is False
    assert status_transition(401, None, from_=401, to=200) is False


# --- contains_sentinel: a planted marker proves reach -------------------------------------

def test_contains_sentinel():
    assert contains_sentinel(_resp(body="...BUGGIN-SENTINEL-42..."), "BUGGIN-SENTINEL-42") is True
    assert contains_sentinel(_resp(body="nothing here"), "BUGGIN-SENTINEL-42") is False


# --- adjudicate: the reviewer verdict is believed only as far as code corroborates it -----

def test_adjudicate_downgrades_contradicted_confirmed():
    outcome, impact, low_conf = adjudicate("confirmed", "high", code_corroborated=False)
    assert outcome == "inconclusive"
    assert impact is None


def test_adjudicate_flags_uncorroborated_confirmed():
    outcome, impact, low_conf = adjudicate("confirmed", "high", code_corroborated=None)
    assert outcome == "confirmed"
    assert impact == "high"
    assert low_conf is True


def test_adjudicate_corroborated_confirmed_is_high_confidence():
    outcome, impact, low_conf = adjudicate("confirmed", "high", code_corroborated=True)
    assert outcome == "confirmed"
    assert impact == "high"
    assert low_conf is False


def test_confirmed_without_reviewer_grade_defaults_to_low():
    # Invariant: a CONFIRMED result ALWAYS carries an impact grade. If the reviewer confirmed but
    # gave no grade, substitute a conservative default "low" on BOTH the uncorroborated (low_conf
    # True) and corroborated (low_conf False) paths; low_confidence still follows corroboration.
    assert adjudicate("confirmed", None, None) == ("confirmed", "low", True)
    assert adjudicate("confirmed", None, True) == ("confirmed", "low", False)


def test_inconclusive_never_becomes_refuted():
    for code in (True, False, None):
        outcome, impact, low_conf = adjudicate("inconclusive", None, code_corroborated=code)
        assert outcome == "inconclusive"
        assert impact is None
        assert low_conf is False


def test_refuted_passes_through_unchanged():
    for code in (True, False, None):
        outcome, impact, low_conf = adjudicate("refuted", None, code_corroborated=code)
        assert outcome == "refuted"
        assert impact is None
        assert low_conf is False


def test_adjudicate_coerces_unknown_impact_grade_to_low():
    """L11: a reviewer impact_grade outside the ImpactGrade literal is coerced to the conservative default
    'low', never passed through verbatim on a CONFIRMED; a valid grade still passes through."""
    assert adjudicate("confirmed", "sev1", None) == ("confirmed", "low", True)       # garbage -> low
    assert adjudicate("confirmed", "HIGH", True) == ("confirmed", "low", False)       # case-mismatch is unknown
    assert adjudicate("confirmed", "critical", True) == ("confirmed", "critical", False)  # valid passes through
    assert adjudicate("confirmed", None, None) == ("confirmed", "low", True)          # None still defaults to low
