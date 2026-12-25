"""Recon parsing robustness under junk / giant / malformed bodies (long-run Phase 3, test 7).

shell_signature / is_spa_shell / sanitize_evidence must stay contained + honest on hostile input: a giant
body (beyond the LabClient's 2 MB cap), binary junk, malformed HTML, a no-script page -- always a safe
fingerprint, bounded output, no crash or catastrophic backtracking. (Redirect chains, offsite redirects,
malformed target URLs, network errors and the 3-refusal stop are already covered in test_recon*.)
"""
from bugginbaby.recon import is_spa_shell, sanitize_evidence, shell_signature


def test_shell_signature_on_giant_body_is_bounded():
    big = "<html><head><title>X</title>" + "<div>junk</div>" * 200_000 + "</head><body>x</body></html>"  # ~3 MB
    title, scripts = shell_signature(big)
    assert title == "X" and isinstance(scripts, tuple)        # parses, no hang / crash


def test_shell_signature_on_binary_junk_is_safe():
    junk = "".join(chr(i % 256) for i in range(5000))         # control chars, nulls, high bytes
    sig = shell_signature(junk)
    assert isinstance(sig[0], str) and isinstance(sig[1], tuple)   # a safe fingerprint, never raises


def test_shell_signature_on_malformed_html_is_safe():
    for body in ("<html><title>unclosed", "<<<>>><script src=", "<title></title", "", None):
        sig = shell_signature(body)
        assert isinstance(sig[0], str) and isinstance(sig[1], tuple)


def test_is_spa_shell_on_junk_and_real_shell():
    assert is_spa_shell("", "<html><title>Root</title></html>") is False        # nothing to fingerprint
    assert is_spa_shell("plain directory listing of /ftp", "<html></html>") is False
    shell = "<html><head><title>Juice Shop</title><script src='main.js'></script></head></html>"
    assert is_spa_shell(shell, shell) is True                 # a genuine shell echo IS caught


def test_sanitize_evidence_bounds_degenerate_and_giant_input():
    out = sanitize_evidence("a" * 100_000 + ' {"k":"v"} ' + "!@#" * 10_000, cap=48)
    assert len(out) <= 48 and "{" not in out and "}" not in out   # bounded + structured punctuation stripped
