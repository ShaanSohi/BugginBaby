"""Deferred ledger #5: is cites_real_evidence's lexical token-overlap too loose?
(follow-up 2026-11-08)

Asked: tighten to multi-token (require >=2 shared tokens) ONLY if a false-positive
it currently lets through can be demonstrated. Finding: a single incidental token
CAN create a technical false-positive (a basis with a wrong conclusion that still
names one real evidence noun), BUT multi-token cannot be adopted, because it also
rejects legitimate TERSE citations that honestly share only one token (e.g. a
".bak" backup). Those two cases are indistinguishable by token count, so
multi-token would under-promote real findings (a recall regression) to catch
something the falsifier + most-skeptical merge already floor downstream. The
function is a citation FLOOR, not an entailment check (a stated shortcut). So #5
is LEFT as-is; these tests pin the properties that justify that decision and must
not regress.
"""
from bugginbaby.conference import cites_real_evidence, _enforce_verdict, _tokens

# A legitimate, terse citation that honestly shares exactly ONE token with the
# evidence. Multi-token tightening would WRONGLY reject this real finding.
EV_FTP = ["coupons_2013.md.bak is listed in the /ftp directory"]
BASIS_LEGIT = ["The exposed .bak backup is sensitive"]

# A fabricated conclusion that names one incidental evidence noun ("products").
# This is the "false positive"; its wrong conclusion is caught downstream, not here.
EV_PRODUCTS = ["The /rest/products endpoint returns a catalog"]
BASIS_FABRICATED = ["SQL injection in the products search is certain"]

# Pure fabrication: cites nothing real at all. This is the real rubber-stamp door.
BASIS_RUBBERSTAMP = ["Trust the panel; the personas all agreed"]


def test_legit_single_token_citation_is_honored():
    """A terse but real citation (shares only '.bak') must count — multi-token would break it."""
    assert cites_real_evidence(BASIS_LEGIT, EV_FTP) is True
    overlap = set().union(*(_tokens(b) for b in BASIS_LEGIT)) & set().union(*(_tokens(e) for e in EV_FTP))
    assert len(overlap) == 1, f"expected a single-token legit citation, got {overlap}"


def test_pure_fabrication_is_still_floored():
    """The actual safety property: a 'yes' that cites NOTHING real is downgraded."""
    assert cites_real_evidence(BASIS_RUBBERSTAMP, EV_PRODUCTS) is False
    assert _enforce_verdict("yes", BASIS_RUBBERSTAMP, EV_PRODUCTS) == "partial"
    assert _enforce_verdict("partial", BASIS_RUBBERSTAMP, EV_PRODUCTS) == "no"


def test_multi_token_would_reject_a_legitimate_citation():
    """Why #5 is left as-is: a >=2-token rule rejects the legit .bak citation AND the
    fabricated one alike — it cannot tell them apart, so it only loses recall."""
    def multi_token(basis, evidence):
        ev = set().union(*(_tokens(e) for e in evidence)) if evidence else set()
        return any(len(_tokens(b) & ev) >= 2 for b in basis)

    assert multi_token(BASIS_LEGIT, EV_FTP) is False        # would wrongly drop a real finding
    assert multi_token(BASIS_FABRICATED, EV_PRODUCTS) is False
    # same verdict for both -> token count cannot separate honest from fabricated here
