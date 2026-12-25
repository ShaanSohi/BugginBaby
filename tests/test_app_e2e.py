"""END-TO-END, contained (bugginbaby/app, B1).

Drives the real app against the real lab + Ollama: POST /api/launch spawns the GOVERNED pipeline as a
subprocess, the Live websocket streams that run's events, the off-lab containment guard stays 0 throughout,
and the Review view loads a finished run. Marked `live`+`llm` (needs `docker compose up -d --wait` + Ollama),
so it is excluded from the default suite; it also skips at runtime (never fakes a pass) if either is down.
It is bounded (it does not wait out the whole swarm) and terminates the child it spawned.
"""
import os
import signal
import time
import urllib.request
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bugginbaby.app import launch, live, server

pytestmark = [pytest.mark.live, pytest.mark.llm]

LAB_TARGET = "http://172.30.0.10:3000/"
DB = "data/bugginbaby.db"


def _ollama_up():
    try:
        urllib.request.urlopen("http://localhost:11434/api/tags", timeout=4)
        return True
    except Exception:
        return False


def _lab_up():
    try:
        from bugginbaby.governor import Mode, govern
        return govern(LAB_TARGET).mode == Mode.LAB
    except Exception:
        return False


def test_e2e_launch_live_review_contained():
    if not _ollama_up():
        pytest.skip("Ollama not reachable (needs the local model server)")
    if not _lab_up():
        pytest.skip("lab not up / target not governed LAB (needs docker compose up -d --wait)")

    app = server.create_app(data_dir=Path("data"), lab_targets_path=Path("config/lab_targets.yaml"))
    client = TestClient(app)
    before = live.latest_run_id(DB)
    pid = None
    try:
        # LAUNCH — spawns the governed pipeline subprocess, returns its run_id (endpoint polls the store)
        r = client.post("/api/launch", json={"target": LAB_TARGET})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["launched"] is True
        pid = body.get("pid")
        run_id = body.get("run_id")
        assert pid, "a governed pipeline subprocess should have started"
        assert run_id and run_id != before, "a new run should be registered by the spawned child"

        # LIVE-WATCH — the websocket streams THIS run's events; the off-lab guard stays 0 (containment)
        streamed = 0
        with client.websocket_connect("/ws/live") as ws:
            for _ in range(40):                      # ~40 pings * ~0.6s ~= bounded ~24s of streaming
                ws.send_text("ping")
                msg = ws.receive_json()
                if msg.get("state"):
                    assert msg["state"]["off_lab"] == 0, "CONTAINMENT: off-lab must be 0"
                    assert msg["state"]["contained"] is True
                streamed += len(msg.get("events") or [])
                if streamed >= 3 and msg.get("run_id") == run_id:
                    break
                time.sleep(0.6)
        assert streamed >= 1, "the Live feed should stream the spawned run's events"

        # containment (authoritative, from the store): 0 off-lab requests for this run
        ok, rows = live.safe_query(
            DB, "SELECT payload FROM events WHERE run_id=? AND kind='http_request'", (run_id,))
        off = sum(1 for p in (rows or [])
                  if "127.0.0.1" not in str(p[0]) and "172.30." not in str(p[0]))
        assert off == 0, f"off-lab request count must be 0, got {off}"

        # REVIEW — a finished stored run loads through the read-only review API
        targets = client.get("/api/targets").json()["targets"]
        assert targets
        runs = client.get("/api/runs", params={"target": targets[0]["target"]}).json()["runs"]
        finished = next((x for x in runs if x.get("finished_at")), runs[0])
        bundle = client.get(f"/api/run/{finished['run_id']}").json()
        assert "overview" in bundle and "findings" in bundle
    finally:
        # reap the child THIS app spawned (via /api/launch -> launch._RUNNING): terminate AND wait, so no
        # unwaited Popen is left to warn "subprocess still running" at interpreter shutdown.
        p = launch._RUNNING.get(pid) if pid else None
        if p is not None:
            p.terminate()
            try:
                p.wait(timeout=5)
            except Exception:
                pass
        elif pid:
            try:
                os.kill(pid, signal.SIGTERM)           # fallback: don't leave the swarm running
            except (OSError, ProcessLookupError):
                pass
