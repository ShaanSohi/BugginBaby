"""Tests for the pure core of the bright-line merge-gate runner (tools/gate.py, FH9 9_006)."""
from tools import gate


def test_primitive_shas_is_line_ending_agnostic():
    """The AST-sha must be identical for CRLF (on-disk, Windows) and LF (git show) source, or the
    barcheck would false-positive on the known CRLF/LF artifact."""
    lf = ("def _real_grounding_bodies():\n    return 1\n\ndef other():\n    return 2\n\n"
          "def _normalize_decision():\n    pass\n\ndef _corroborate():\n    pass\n")
    crlf = lf.replace("\n", "\r\n")
    assert gate.primitive_shas(lf) == gate.primitive_shas(crlf)
    assert set(gate.primitive_shas(lf)) == {"_real_grounding_bodies", "_normalize_decision", "_corroborate"}


def test_offlab_count_only_counts_non_loopback_non_labnet():
    rows = [
        '{"endpoint": "http://127.0.0.1:3000/rest/products"}',   # loopback gateway -> ok
        '{"target_url": "http://172.30.0.10:3000/api"}',         # labnet -> ok
        '{"endpoint": "http://example.com/x"}',                  # off-lab
    ]
    assert gate.offlab_count(rows) == 1
