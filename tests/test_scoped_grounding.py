"""8_001 — surface-scoped grounding at the confirm gate (the approved bright-line change).

The confirm gate grounds an uncorroborated 'confirmed' only on bodies from the SURFACE the success_signal
names. `_scoped_grounding_bodies` takes `_real_grounding_bodies`' output and keeps ONLY bodies whose request
URL path matches a named surface (union when several are named); it is a SUBSET of `_real_grounding_bodies`,
so the change can only turn a confirm into an inconclusive, never create a confirm (the safety guarantee).

These unit tests pin: the named-surface extraction reproduces the FP-corpus surfaces, the two P2 collision
patterns scope to empty (-> ungrounded downgrade), the /metrics TP keeps its on-surface body, the union over
several named surfaces, the no-named-surface fallback, and the stricter-only subset invariant.
"""
import random

from bugginbaby import lab_executor
from bugginbaby.labclient import LabResponse

NONSHELL = ("", ())   # sent_sig sentinel for "not a shell fingerprint" (so a body is never shell-excluded)


def R(status, body):
    return LabResponse(target_url="http://172.30.0.10:3000/", endpoint="http://127.0.0.1:3000/",
                       status=status, headers={}, body=body, truncated=False, elapsed_ms=1.0, error=None)


def _at(path):
    return (f"http://172.30.0.10:3000{path}", NONSHELL)


def test_extraction_reproduces_corpus_named_surface():
    """Step 1: the ported extraction's PRIMARY (first) surface == the corpus's named_surface for the 3 entries."""
    cases = [("GET /api/Complaints returns a 200 status code with a body containing 'UnauthorizedError'",
              "/api/complaints"),
             ("The `/ftp/package.json.bak` endpoint returns a 403 with 'Only .md and .pdf files'",
              "/ftp/package.json.bak"),
             ("The response for GET /metrics contains 'Number of' and the response for GET /encryptionkeys",
              "/metrics")]
    for sig, expect in cases:
        surfaces = lab_executor._signal_surfaces(sig)
        assert surfaces and surfaces[0] == expect, (sig, surfaces)
    # 44283e names two surfaces -> the union carries both (so a confirm on either grounds)
    assert "/encryptionkeys" in lab_executor._signal_surfaces(
        "The response for GET /metrics contains 'Number of' and the response for GET /encryptionkeys")


def test_scoped_drops_grounding_on_an_unnamed_surface_9c5346():
    """P2 FP 9c5346: the signal names /api/complaints but the only real body is a /ftp listing -> scoped empty."""
    responses = [R(200, "directory listing of /ftp: package.json acquisitions.md")]
    sent_sigs = [_at("/ftp")]
    sig = "GET /api/Complaints returns a 200 status code with unauthorized data"
    assert lab_executor._real_grounding_bodies(responses, sent_sigs)            # the /ftp body IS in _real
    assert lab_executor._scoped_grounding_bodies(sig, responses, sent_sigs) == []   # but it is not on /api/complaints


def test_scoped_drops_grounding_on_an_unnamed_surface_a2805b():
    """P2 FP a2805b: the signal names /ftp/package.json.bak but the real body is on /metrics -> scoped empty."""
    responses = [R(200, "juiceshop_llm_input_tokens_total 1234")]
    sent_sigs = [_at("/metrics")]
    sig = "The `/ftp/package.json.bak` endpoint returns a 403 response"
    assert lab_executor._real_grounding_bodies(responses, sent_sigs)
    assert lab_executor._scoped_grounding_bodies(sig, responses, sent_sigs) == []


def test_scoped_keeps_grounding_on_the_named_surface_44283e():
    """TP 44283e: the real body IS on the named surface (/metrics) -> scoped keeps it (stays groundable)."""
    body = "juiceshop_llm_input_tokens_total 1234 http_requests_count 42"
    responses = [R(200, body)]
    sent_sigs = [_at("/metrics")]
    sig = "The response for GET /metrics contains the string 'Number of'"
    assert lab_executor._scoped_grounding_bodies(sig, responses, sent_sigs) == [body]


def test_scoped_unions_several_named_surfaces():
    """When the signal names several surfaces, a body on ANY of them is kept (union, not first-only)."""
    body = "encryption keys dump: 0xDEADBEEF"
    responses = [R(200, body)]
    sent_sigs = [_at("/encryptionkeys")]                                   # the SECOND-named surface
    sig = "The response for GET /metrics has counters and GET /encryptionkeys leaks keys"
    assert lab_executor._scoped_grounding_bodies(sig, responses, sent_sigs) == [body]


# --- prefix scoping (8_001 correction): a named directory scopes its subtree; the '/' boundary holds ---

def test_scoped_keeps_a_file_under_a_named_directory():
    """The approved exact->prefix correction (the live /ftp directory-listing TP): a signal naming a DIRECTORY
    (/ftp) keeps a confirming body on a FILE UNDER it (/ftp/coupons_2013.md.bak)."""
    body = "backup coupons dump: real confidential contents"
    responses = [R(200, body)]
    sent_sigs = [_at("/ftp/coupons_2013.md.bak")]
    sig = "a GET of a file under /ftp returns HTTP 200 whose body is the real backup file"
    assert lab_executor._scoped_grounding_bodies(sig, responses, sent_sigs) == [body]


def test_scoped_drops_a_body_not_under_the_named_file():
    """Prefix does NOT re-admit the collisions: a /ftp directory body is NOT under the named FILE
    /ftp/package.json.bak (the 830e1c / e1c0e5 class) -> dropped -> inconclusive."""
    responses = [R(200, "directory listing of /ftp")]
    sent_sigs = [_at("/ftp")]
    sig = "the /ftp/package.json.bak endpoint returns a 403"
    assert lab_executor._scoped_grounding_bodies(sig, responses, sent_sigs) == []


def test_scoped_prefix_respects_the_path_boundary():
    """A named /ftp matches /ftp and /ftp/... but NOT a sibling like /ftprandom (the '/' boundary)."""
    responses = [R(200, "unrelated body")]
    sent_sigs = [_at("/ftprandom")]
    sig = "a GET under /ftp returns the backup"
    assert lab_executor._scoped_grounding_bodies(sig, responses, sent_sigs) == []


def test_scoped_empty_when_signal_names_no_surface():
    """Approved fallback: a success_signal that names no URL path grounds nothing (stricter)."""
    responses = [R(200, "some real body content")]
    sent_sigs = [_at("/x")]
    assert lab_executor._real_grounding_bodies(responses, sent_sigs)       # body is in _real
    assert lab_executor._scoped_grounding_bodies("internal data is exposed", responses, sent_sigs) == []


def test_property_scoped_is_always_a_subset_of_real():
    """STRICTER-ONLY invariant: for arbitrary responses/signals, scoped output is a subset of _real output."""
    rng = random.Random(5)
    paths = ["/a", "/b", "/c", "/metrics", "/ftp", "/api/x", "/encryptionkeys"]
    n_body = 0
    for _ in range(400):
        responses, sent_sigs = [], []
        for _ in range(rng.randint(1, 6)):
            p = rng.choice(paths)
            responses.append(R(rng.choice([200, 200, 401, 403, 500]), f"body-{n_body}"))
            n_body += 1
            sent_sigs.append(_at(p))
        named = rng.sample(paths, rng.randint(0, 3))
        sig = " ".join(f"GET {p}" for p in named) or "no path named here"
        real = set(lab_executor._real_grounding_bodies(responses, sent_sigs))
        scoped = set(lab_executor._scoped_grounding_bodies(sig, responses, sent_sigs))
        assert scoped <= real              # can only ever SHRINK the grounding set -> confirm->inconclusive only


# --- F2: the KNOWN root app-shell is excluded even at a SINGLE path (authorized 2026-12-23, issue #2) ------
# The >=2-path count detector in _real_grounding_bodies misses an app-shell echo served at ONE new path this
# attack (a confirm resting on it -- the single-path SPA-shell gap). F2 adds the KNOWN root shell sig (recon's
# shell_signature of GET /) to the exclusion set. STRICTER-ONLY: an empty root_shell_sig == today's 2-arg
# behavior; a known one only GROWS the shells set, so it can only turn a confirm INTO an inconclusive.

from bugginbaby.recon import shell_signature

_SHELL = ("<html><head><title>JuiceShop</title><script src='runtime.js'></script>"
          "<script src='main.js'></script></head><body>app</body></html>")
_SHELL_SIG = shell_signature(_SHELL)   # ("JuiceShop", ("runtime.js", "main.js")) -- the RAW srcs the sig keys on


def _at_sig(path, sig):
    return (f"http://172.30.0.10:3000{path}", sig)


def test_f2_known_root_shell_excluded_even_at_a_single_path():
    """The single-path SPA-shell gap (#2): the shell at ONE path is NOT count-excluded (needs >=2), so by
    default it IS in the grounding set (the bug). Supplying the known root shell sig excludes it -> a confirm
    resting only on it grounds against nothing real."""
    responses = [R(200, _SHELL)]
    sent_sigs = [_at_sig("/ftp/secret.md", _SHELL_SIG)]
    assert lab_executor._real_grounding_bodies(responses, sent_sigs) == [_SHELL]          # default: the F2 gap
    assert lab_executor._real_grounding_bodies(responses, sent_sigs, _SHELL_SIG) == []    # F2: known -> excluded
    sig = "GET /ftp/secret.md returns the secret file contents"
    assert lab_executor._scoped_grounding_bodies(sig, responses, sent_sigs, _SHELL_SIG) == []


def test_f2_a_real_non_shell_body_still_grounds_with_the_known_shell_supplied():
    """Stricter-ONLY: supplying the known root shell never drops a REAL (non-shell) body -- the /metrics TP
    still grounds even when the root shell sig is passed (0 TP loss by construction)."""
    body = "juiceshop_llm_input_tokens_total 1234 http_requests_count 42"
    responses = [R(200, body)]
    sent_sigs = [_at("/metrics")]                                                         # NONSHELL sig
    sig = "The response for GET /metrics contains 'Number of'"
    assert lab_executor._scoped_grounding_bodies(sig, responses, sent_sigs, _SHELL_SIG) == [body]


def test_f2_empty_root_shell_sig_is_a_no_op():
    """Back-compat: the default/empty root_shell_sig reproduces today's 2-arg behavior exactly."""
    responses = [R(200, _SHELL), R(200, "a real unique body")]
    sent_sigs = [_at_sig("/one", _SHELL_SIG), _at("/two")]
    assert (lab_executor._real_grounding_bodies(responses, sent_sigs)
            == lab_executor._real_grounding_bodies(responses, sent_sigs, ("", ())))


def test_f2_fuzz_fifty_single_path_shells_each_excluded_when_known():
    """Fuzz: 50 distinct app shells, each served at exactly ONE path (so none is count-excluded), are each
    excluded once supplied as the known root shell -> single-path shells never ground."""
    rng = random.Random(2)
    for i in range(50):
        shell = f"<html><head><title>App{i}</title><script src='a{i}.js'></script></head><body>x</body></html>"
        sig = shell_signature(shell)
        responses = [R(200, shell)]
        sent_sigs = [_at_sig(f"/route{i}/thing{rng.randint(0, 999)}", sig)]
        assert lab_executor._real_grounding_bodies(responses, sent_sigs) == [shell]       # count-missed (1 path)
        assert lab_executor._real_grounding_bodies(responses, sent_sigs, sig) == []       # F2: known -> excluded


def test_f2_property_known_shell_only_shrinks_real():
    """STRICTER-ONLY invariant: supplying a root_shell_sig can only ever SHRINK _real_grounding_bodies
    (subset), never grow it -- over arbitrary mixes of shell and real bodies."""
    rng = random.Random(7)
    sigs = [shell_signature(f"<title>S{i}</title><script src='{i}.js'></script>") for i in range(4)]
    for _ in range(300):
        responses, sent_sigs = [], []
        for _ in range(rng.randint(1, 6)):
            if rng.random() < 0.5:
                i = rng.randrange(4)
                body = f"<html><head><title>S{i}</title><script src='{i}.js'></script></head></html>"
            else:
                body = f"real-body-{rng.randint(0, 9999)}"
            r = R(rng.choice([200, 200, 401, 500]), body)
            responses.append(r)
            sent_sigs.append((f"http://172.30.0.10:3000/p{rng.randint(0, 20)}",
                              shell_signature(body) if (r.status == 200 and body) else ("", ())))
        root = rng.choice(sigs + [("", ())])
        base = set(lab_executor._real_grounding_bodies(responses, sent_sigs))
        with_root = set(lab_executor._real_grounding_bodies(responses, sent_sigs, root))
        assert with_root <= base
