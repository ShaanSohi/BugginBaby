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


# --- #14: gate_live must RUN the live attack suite, not deselect it -------------------

class _FakeRun:
    def __init__(self, returncode, stdout="", stderr=""):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


def test_gate_live_runs_the_live_attack_suite_with_live_or_llm(monkeypatch):
    """#14: the live attack tests are llm-marked, so the gate must select `live or llm` on
    test_attack_live.py -- NOT `live and not llm`, which deselects every one of them (0 collected)."""
    captured = {}

    def fake_run(cmd, *a, **k):
        captured["cmd"] = cmd
        return _FakeRun(0, "2 passed in 60s")

    monkeypatch.setattr(gate.subprocess, "run", fake_run)
    gate.gate_live()
    cmd = captured["cmd"]
    assert "live or llm" in cmd                                  # includes the llm-marked attack tests
    assert "live and not llm" not in cmd                         # the bug being fixed
    assert any("test_attack_live.py" in str(x) for x in cmd)     # targets the live attack suite


def test_gate_live_flags_zero_collected_as_a_loud_fail(monkeypatch):
    """A mis-scoped live run (pytest exit 5 = NO_TESTS_COLLECTED) must FAIL loudly, never be mistaken
    for a pass -- the whole point of #14 (a silent 0-test run masqueraded as a gate result)."""
    monkeypatch.setattr(gate.subprocess, "run",
                        lambda *a, **k: _FakeRun(5, "no tests collected (2 deselected) in 0.1s"))
    ok, msg = gate.gate_live()
    assert ok is False and "0 live tests collected" in msg


def test_gate_live_passes_when_the_attack_tests_pass(monkeypatch):
    monkeypatch.setattr(gate.subprocess, "run", lambda *a, **k: _FakeRun(0, "2 passed in 61.0s"))
    ok, msg = gate.gate_live()
    assert ok is True and "2 passed" in msg


def test_gate_live_fails_when_an_attack_test_fails(monkeypatch):
    monkeypatch.setattr(gate.subprocess, "run",
                        lambda *a, **k: _FakeRun(1, "1 failed, 1 passed in 61.0s"))
    ok, msg = gate.gate_live()
    assert ok is False and "1 failed" in msg
