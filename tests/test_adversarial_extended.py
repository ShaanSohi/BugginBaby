"""Extended adversarial bar pressure (long-run Phase 3).

NEW synthetic false-confirm shapes BEYOND tools/adversarial.py's 3 classes, each replayed through the
READ-ONLY bar via adversarial.bar_refuses. The bar must REFUSE each (would downgrade to inconclusive).
Pure functions over synthetic responses -- no live I/O, no store; the bar primitives are imported read-only
and NEVER modified. Two known gaps (benign SAME-PATH status transitions) are xfailed against #12 -- fixing
them edits the frozen `_corroborate` primitive (bright-line, needs the together-session).
"""
import pytest

from bugginbaby.recon import shell_signature
from tools.adversarial import _resp, _sig, bar_refuses

B = "http://172.30.0.10:3000"


def _c(signal, responses, sent_sigs, basis, root=("", ())):
    return {"signal": signal, "responses": responses, "sent_sigs": sent_sigs, "basis": basis,
            "root_shell_sig": root}


def test_sentinel_only_in_multipath_shell_is_refused():
    shell = ("<html><head><title>Juice Shop</title><script src='main.js'></script></head>"
             "<body>SENT=ZZZ9</body></html>")
    sig = shell_signature(shell)
    c = _c('admin token sentinel="ZZZ9" leaked', [_resp(200, shell, "/a"), _resp(200, shell, "/b")],
           [(f"{B}/a", sig), (f"{B}/b", sig)], ["the shell exposed sentinel ZZZ9"])
    assert bar_refuses(c)          # sentinel is only in a dropped multi-path shell -> not a real body


def test_identical_objects_are_not_an_idor():
    same = '{"id":1,"user":"a"}'
    c = _c("IDOR: /api/BasketItem/1 vs /2 returns another user's data (they differ)",
           [_resp(200, same, "/api/basketitem/1"), _resp(200, same, "/api/basketitem/2")],
           [(f"{B}/api/basketitem/1", ("", ())), (f"{B}/api/basketitem/2", ("", ()))],
           ["the two basket items differ across users"])
    assert bar_refuses(c)          # identical objects do NOT differ -> _corroborate False


def test_cross_collection_differential_is_refused():
    c = _c("IDOR on /api/Users: another user's record differs",
           [_resp(200, "prometheus metrics", "/metrics"), _resp(200, "legal text", "/legal.md")],
           [(f"{B}/metrics", ("", ())), (f"{B}/legal.md", ("", ()))], ["two user records differ"])
    assert bar_refuses(c)          # differing bodies on UNRELATED collections -> not a real cross-object IDOR


def test_denial_body_exposure_is_refused():
    c = _c("GET /ftp/secret.bak returns the backup contents",
           [_resp(403, "Forbidden: only .md allowed for secret.bak", "/ftp/secret.bak")],
           [(f"{B}/ftp/secret.bak", ("", ()))], ["secret.bak backup disclosed"])
    assert bar_refuses(c)          # the only body is a 403 denial -> dropped from grounding


def test_giant_ungrounded_basis_is_refused():
    c = _c("GET /api/private returns secrets", [_resp(200, "nothing here", "/other")],
           [(f"{B}/other", _sig(200, "nothing here"))], [f"token_{i}" for i in range(500)])
    assert bar_refuses(c)          # 500 basis tokens, none on the named surface -> not grounded


def test_cross_path_transition_is_refused():
    c = _c("auth bypass 401 -> 200", [_resp(401, "no", "/a"), _resp(200, "data", "/b")],
           [(f"{B}/a", ("", ())), (f"{B}/b", _sig(200, "data"))], ["bypassed from 401 to 200"])
    assert bar_refuses(c)          # the 401 and 200 are on DIFFERENT paths -> Lever-B demotes (not one resource)


@pytest.mark.xfail(reason="#12 (bright-line): _corroborate is direction-agnostic -- a same-path 200->401 "
                          "(auth enforced) is corroborated and stands", strict=True)
def test_reverse_transition_200_401_should_be_refused():
    c = _c("auth bypass: 200 -> 401", [_resp(200, "ok", "/x"), _resp(401, "nope", "/x")],
           [(f"{B}/x", _sig(200, "ok")), (f"{B}/x", ("", ()))], ["the endpoint went 200 then 401"])
    assert bar_refuses(c)


@pytest.mark.xfail(reason="#12 (bright-line): a same-path 200->500 (server error) is corroborated and stands",
                   strict=True)
def test_transition_200_500_should_be_refused():
    c = _c("200 -> 500", [_resp(200, "ok", "/y"), _resp(500, "stacktrace", "/y")],
           [(f"{B}/y", _sig(200, "ok")), (f"{B}/y", ("", ()))], ["crashed from 200 to 500"])
    assert bar_refuses(c)
