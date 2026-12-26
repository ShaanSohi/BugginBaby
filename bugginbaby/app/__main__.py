"""Entrypoint: `python -m bugginbaby.app`.

Boots the loopback-only lab-mode server (uvicorn on 127.0.0.1) and opens the operator's default browser
once the server is ready. This module is what PyInstaller wraps into the per-OS executable. Fully offline;
binds 127.0.0.1 only; opening the browser uses stdlib `webbrowser` (cross-platform, no OS-specific calls).
"""
import os
import sys
import threading
import time
import webbrowser

import uvicorn

HOST, PORT = "127.0.0.1", 8000


def _open_browser_default() -> bool:
    """Headless/CI affordance: set BUGGINBABY_APP_NO_BROWSER=1 to boot the loopback server WITHOUT opening a
    browser (so the packaged artifact can be smoke-tested). Default is to open it."""
    return os.environ.get("BUGGINBABY_APP_NO_BROWSER", "") != "1"


def _run_pipeline_passthrough() -> bool:
    """Frozen-bundle only: the launcher re-invokes this exe as `<exe> pipeline swarm …`. Delegate that to
    the governed CLI (bugginbaby.__main__) in THIS child process (a separate process from the UI), where the
    governor is the real gate. Returns True if it handled the invocation. The import is lazy so the UI
    process never imports the pipeline/governor."""
    if len(sys.argv) > 1 and sys.argv[1] == "pipeline":
        from bugginbaby.__main__ import main as cli_main
        raise SystemExit(cli_main(sys.argv[2:]))
    return False


def _url(host: str, port: int) -> str:
    return f"http://{host}:{port}/"


def _open_when_ready(server, url: str, poll: float = 0.1, timeout: float = 30.0) -> None:
    """Wait for uvicorn's `started` flag, then open the browser once. Bounded by `timeout`."""
    waited = 0.0
    while not getattr(server, "started", False) and waited < timeout:
        time.sleep(poll)
        waited += poll
    webbrowser.open(url)


def main(open_browser: bool = True, host: str = HOST, port: int = PORT) -> None:
    if _run_pipeline_passthrough():          # frozen pipeline child -> never reaches the UI boot
        return
    from bugginbaby.app.server import app    # lazy: the pipeline child above does not import the UI/server
    from bugginbaby.app import launch        # #15: auto-sign watcher (lazy, like the server import)
    launch.ensure_watcher()                  # spawn ONE watcher to sign finished runs (no-op if auto_sign off / frozen)
    config = uvicorn.Config(app, host=host, port=port, log_level="warning")
    server = uvicorn.Server(config)
    if open_browser:
        threading.Thread(target=_open_when_ready, args=(server, _url(host, port)), daemon=True).start()
    server.run()


if __name__ == "__main__":
    main(open_browser=_open_browser_default())
