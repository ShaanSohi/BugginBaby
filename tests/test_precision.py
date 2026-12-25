"""#7 fix A -- the intended-public allowlist (bugginbaby/precision.py). Landed via "Fixes #7".

Stricter-only: an UNCORROBORATED confirm whose claim names ONLY endpoints the target INTENDS to be public
is reaching intended data -> inconclusive. The fix can only ever turn a confirm INTO an inconclusive
(recall-safe). The cases mirror the #7 shadow-replay matrix (docs/goldset/PRECISION_MATRIX.md): A downgrades
ONLY the /api/Challenges intended-public claim; the /ftp + /metrics + /rest/admin exposures and any
corroborated confirm are KEPT -> zero recall loss (precision 0.625 -> 0.714, recall held 1.0).
"""
from bugginbaby import precision


def case(signal, *, corroborated=None):
    return {"named_surfaces": precision.signal_surfaces(signal), "corroborated": corroborated}


# -- signal_surfaces: the url-path tokens a signal names, MIME-subtype noise dropped --

def test_signal_surfaces_extracts_paths_and_drops_mime_noise():
    s = "GET /api/Challenges -> 200 application/json ~67B :: status success"
    assert precision.signal_surfaces(s) == ["/api/challenges"]   # /json (MIME subtype) dropped, path normalized


def test_signal_surfaces_dedupes_and_normalizes():
    assert precision.signal_surfaces("/ftp/ and /FTP?q=1 and /ftp") == ["/ftp"]


# -- intended_public_downgrade: the five behaviors the fix must have --

def test_api_challenges_claim_is_downgraded():                       # /api/Challenges -> inconclusive
    assert precision.intended_public_downgrade(
        case("GET /api/Challenges -> 200 :: data id 1 key password")) == "intended-public"


def test_ftp_exposure_stands():                                      # /ftp -> stands (a real exposure)
    assert precision.intended_public_downgrade(
        case("GET /ftp/package.json.bak -> 200 text/html ~1934B")) is None


def test_corroborated_public_confirm_stands():                       # corroborated -> stands
    assert precision.intended_public_downgrade(
        case("GET /api/Challenges -> 200", corroborated=True)) is None


def test_mixed_claim_stands():                                       # names a non-public surface too -> stands
    assert precision.intended_public_downgrade(
        case("GET /api/Challenges and GET /ftp/package.json.bak -> 200")) is None


def test_empty_allowlist_is_a_noop():                                # empty allowlist -> never downgrades
    assert precision.intended_public_downgrade(
        case("GET /api/Challenges -> 200"), intended_public=set()) is None


def test_signal_with_no_named_surface_stands():                      # no surfaces named -> nothing to judge
    assert precision.intended_public_downgrade({"named_surfaces": [], "corroborated": None}) is None


# -- recall proof: every real exposure the matrix keeps (zero TP loss) --

def test_real_exposures_are_all_kept():
    for signal in ("The response for GET /metrics contains 'Number of'",            # /metrics
                   "GET /rest/admin/application-version -> 200 :: version 20.3.0",  # /rest/admin info
                   "GET /ftp/package.json.bak -> 200 text/html"):                   # /ftp subtree
        assert precision.intended_public_downgrade(case(signal)) is None
