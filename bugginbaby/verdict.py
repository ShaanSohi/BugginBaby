"""verdict.py — the three-valued, evidence-grounded verdict logic (DESIGN §M5, Decision 3).

The project's recurring hazard is 7B-model overconfidence: a FALSE "confirmed" poisons the future
eval set worse than a miss. So the verdict is CONSERVATIVE and three-valued — CONFIRMED / REFUTED /
INCONCLUSIVE — where INCONCLUSIVE (precondition unmet, network/target error, cap reached, blocked)
is NEVER conflated with REFUTED, and the harness prefers INCONCLUSIVE over a shaky CONFIRMED.

Two layers of evidence:
  * CODE-CHECKS adjudicate where the plan's success_signal is mechanically checkable — a real
    differential (`responses_differ`, the IDOR primitive), a status transition (`status_transition`,
    e.g. 401 -> 200 auth bypass), or a planted sentinel (`contains_sentinel`). These are facts about
    the stored LabResponses, not judgements.
  * The REVIEWER AGENT judges the raw transcript where no mechanical check fits; `adjudicate` then
    believes its "confirmed" only as far as a code-check corroborates it (see below). A reviewer
    verdict that is NOT "confirmed" ("refuted"/"inconclusive") is passed through unchanged — this
    module only ever *downgrades* confidence, never upgrades it.

PURE module: no I/O, no network, no LLM calls. It imports only `bugginbaby.*` and stdlib, so it can
never become a second network path — `test_only_labclient_touches_the_network` enforces that.
"""
from typing import Literal

from bugginbaby.executor import Outcome
from bugginbaby.labclient import LabResponse

# Impact grade is reported ONLY alongside a surviving "confirmed"; a downgraded or non-confirmed
# verdict carries no grade (None), because there is no established impact to grade.
ImpactGrade = Literal["low", "medium", "high", "critical"]


def responses_differ(a: LabResponse, b: LabResponse) -> bool:
    """The IDOR primitive: a material difference between two responses (the attacker's own object
    vs another user's object). "Material" = a different HTTP status OR a different body. Bodies are
    compared directly; identical bodies do NOT differ."""
    return a.status != b.status or a.body != b.body


def status_transition(before: int | None, after: int | None, *, from_: int, to: int) -> bool:
    """True iff the status moved exactly `from_` -> `to` (e.g. 401 -> 200, an auth bypass). A `None`
    status (the request failed at the network level) is never part of a transition."""
    if before is None or after is None:
        return False
    return before == from_ and after == to


def contains_sentinel(resp: LabResponse, sentinel: str) -> bool:
    """True iff `sentinel` appears in the response body (case-sensitive substring match). Used when a
    planted marker proves the attack reached the data it was meant to reach."""
    return sentinel in resp.body


def adjudicate(
    reviewer_outcome: str,
    reviewer_impact: str | None,
    code_corroborated: bool | None,
) -> tuple[Outcome, ImpactGrade | None, bool]:
    """Reconcile the reviewer agent's verdict with the available code-check into the final
    `(outcome, impact_grade, low_confidence)`.

    Conservative by construction — this function only lowers confidence, never raises it:
      * reviewer "confirmed" + code_corroborated is False (a mechanical check CONTRADICTS the
        reviewer) -> ("inconclusive", None, False): prefer inconclusive over a shaky confirmed.
      * reviewer "confirmed" + code_corroborated is None (no mechanical check was available) ->
        ("confirmed", reviewer_impact, True): the reviewer stands, but flagged low-confidence.
      * reviewer "confirmed" + code_corroborated is True (a check agrees) ->
        ("confirmed", reviewer_impact, False): high-confidence.
      * reviewer "refuted"/"inconclusive" (anything but "confirmed") passes through unchanged:
        (reviewer_outcome, None, False). Never upgraded, whatever the code-check says.
    """
    if reviewer_outcome != "confirmed":
        # Refuted / inconclusive are never upgraded, and carry no impact grade or low-conf flag.
        return reviewer_outcome, None, False  # type: ignore[return-value]
    if code_corroborated is False:
        # A mechanical check contradicts the reviewer: drop to inconclusive, drop the impact grade.
        return "inconclusive", None, False
    if code_corroborated is None:
        # No code-check available: the reviewer stands, but is flagged lower-confidence.
        return "confirmed", reviewer_impact, True  # type: ignore[return-value]
    # code_corroborated is True: reviewer and code agree -> high-confidence confirmed.
    return "confirmed", reviewer_impact, False  # type: ignore[return-value]
