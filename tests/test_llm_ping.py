"""#13: llm.ping() -- the confer watchdog's model-backend health check (offline; the call is stubbed)."""
from bugginbaby import llm


def _spec():
    return type("S", (), {"model": "m", "backend": "ollama", "params": {}})()


def test_ping_true_when_backend_responds(monkeypatch):
    monkeypatch.setattr(llm, "model_for", lambda role: _spec())
    monkeypatch.setattr(llm, "_run_bounded", lambda fn, t: "ok")        # the backend returned in time
    assert llm.ping() is True


def test_ping_false_when_backend_times_out(monkeypatch):
    monkeypatch.setattr(llm, "model_for", lambda role: _spec())

    def wedged(fn, t):
        raise TimeoutError("backend wedged")

    monkeypatch.setattr(llm, "_run_bounded", wedged)
    assert llm.ping() is False


def test_ping_false_on_any_backend_error(monkeypatch):
    monkeypatch.setattr(llm, "model_for", lambda role: _spec())

    def boom(fn, t):
        raise RuntimeError("connection refused")

    monkeypatch.setattr(llm, "_run_bounded", boom)
    assert llm.ping() is False
