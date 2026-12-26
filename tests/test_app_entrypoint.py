"""The app entrypoint (bugginbaby/app/__main__.py, M-APP step 5): boot uvicorn on 127.0.0.1 and open the
default browser when the server is ready. This is what PyInstaller wraps. Loopback-only; fully offline.
Tests avoid actually serving (a fake server) and avoid launching a real browser (monkeypatched open).
"""
from bugginbaby.app import __main__ as entry


def test_url_is_loopback():
    assert entry._url("127.0.0.1", 8000) == "http://127.0.0.1:8000/"


def test_open_when_ready_opens_the_browser_once(monkeypatch):
    opened = []
    monkeypatch.setattr(entry.webbrowser, "open", lambda u: opened.append(u))

    class ReadyServer:
        started = True

    entry._open_when_ready(ReadyServer(), "http://127.0.0.1:8000/", poll=0.001, timeout=1.0)
    assert opened == ["http://127.0.0.1:8000/"]


def test_browser_default_respects_headless_env(monkeypatch):
    """A frozen artifact can be smoke-tested (and CI-smoke-tested) without popping a browser."""
    monkeypatch.delenv("BUGGINBABY_APP_NO_BROWSER", raising=False)
    assert entry._open_browser_default() is True
    monkeypatch.setenv("BUGGINBABY_APP_NO_BROWSER", "1")
    assert entry._open_browser_default() is False


def test_main_binds_loopback_only_and_runs(monkeypatch):
    from bugginbaby.app import launch as _launch
    captured = {}
    watcher_calls = []
    # #15: main() boots the auto-sign watcher -- ISOLATE it here. Without this the test spawned a REAL
    # persistent `tools.transcript watch` subprocess on every suite run (an orphan-watcher leak).
    monkeypatch.setattr(_launch, "ensure_watcher", lambda: watcher_calls.append(1))

    class FakeServer:
        def __init__(self, config):
            captured["host"] = config.host
            captured["port"] = config.port

        def run(self):
            captured["ran"] = True

    monkeypatch.setattr(entry.uvicorn, "Server", FakeServer)
    entry.main(open_browser=False, host="127.0.0.1", port=8123)
    assert captured["host"] == "127.0.0.1"                     # never 0.0.0.0
    assert captured["ran"] is True
    assert watcher_calls == [1]                                # the entrypoint wires the watcher boot (isolated)
