"""The app under load (long-run Phase 3, test 5).

Concurrent read-only API calls, concurrent launches + rapid launch/terminate (spawn mocked -- no real
pipeline), a websocket event flood, and review on a large run. The app stays READ-ONLY (never writes the
store), containment stays off-lab 0, STOP only ends its own children, and nothing crashes (no 5xx).
In-process TestClient -- no real network, no docker.
"""
import asyncio
import concurrent.futures as cf
import sqlite3

import pytest
from fastapi.testclient import TestClient

from bugginbaby.app import launch, server
from tests.review_fixture import build_fixture


@pytest.fixture
def client(tmp_path):
    asyncio.run(build_fixture(tmp_path))
    lab = tmp_path / "lab_targets.yaml"
    lab.write_text("targets:\n  - name: Juice Shop (lab)\n    url: http://172.30.0.10:3000/\n", encoding="utf-8")
    app = server.create_app(data_dir=tmp_path, lab_targets_path=lab)
    return TestClient(app), tmp_path


def _counts(tmp_path):
    con = sqlite3.connect(str(tmp_path / "bugginbaby.db"))
    try:
        return con.execute("SELECT (SELECT count(*) FROM events), (SELECT count(*) FROM reports)").fetchone()
    finally:
        con.close()


def test_concurrent_readonly_api_is_contained_and_read_only(client):
    c, tmp_path = client
    rid = c.get("/api/runs/recent").json()["runs"][0]["run_id"]
    before = _counts(tmp_path)

    def hit(_n):
        for ep in (f"/api/run/{rid}", f"/api/run/{rid}/wire", f"/api/run/{rid}/surfaces", "/api/runs/recent"):
            if c.get(ep).status_code != 200:
                return False
        return True

    with cf.ThreadPoolExecutor(max_workers=16) as ex:
        assert all(ex.map(hit, range(64)))                 # 64 x 4 = 256 concurrent read-only calls, all 200
    assert _counts(tmp_path) == before                     # READ-ONLY: not a single store row written
    assert c.get(f"/api/run/{rid}/wire").json()["contained"] is True   # containment: off-lab 0


def test_concurrent_launch_and_rapid_terminate_never_crashes(client, monkeypatch):
    c, _tmp = client
    launch._RUNNING.clear()
    n = {"i": 0}

    class _P:
        def __init__(self, pid):
            self.pid, self._alive = pid, True
        def poll(self):
            return None if self._alive else 0
        def terminate(self):
            self._alive = False

    def _fake_popen(*a, **k):
        n["i"] += 1
        return _P(6000 + n["i"])
    monkeypatch.setattr(launch.subprocess, "Popen", _fake_popen)
    monkeypatch.setattr(server, "_await_new_run", lambda *a, **k: f"run-{n['i']}")

    def launch_then_stop(_k):
        r = c.post("/api/launch", json={"target": "http://172.30.0.10:3000/"})
        rid = r.json().get("run_id") if r.status_code == 200 else None
        s = c.post("/api/stop", json={"run_id": rid or "nope"}).status_code if rid else 404
        return r.status_code, s

    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(launch_then_stop, range(16)))
    assert all(lc == 200 for lc, _ in results)             # every launch accepted (spawn mocked)
    assert all(sc in (200, 404) for _, sc in results)      # stop own child or lost a race -- never a 5xx crash


def test_review_and_ws_on_a_flooded_run(client):
    c, tmp_path = client
    rid = c.get("/api/runs/recent").json()["runs"][0]["run_id"]
    con = sqlite3.connect(str(tmp_path / "bugginbaby.db"))
    con.executemany("INSERT INTO events(run_id,ts,kind,agent,payload) VALUES(?,?,?,?,?)",
                    [(rid, "t", "http_request", "x",
                      '{"endpoint": "http://127.0.0.1:3000/x", "target_url": "http://172.30.0.10:3000/x", "status": 200}')
                     for _ in range(1500)])
    con.commit(); con.close()

    bundle = c.get(f"/api/run/{rid}").json()               # review on a large run: no crash, bounded
    assert "overview" in bundle and "findings" in bundle
    led = c.get(f"/api/run/{rid}/wire").json()
    assert led["off_lab"] == 0 and led["contained"] is True   # 1500 loopback requests -> still sealed
    with c.websocket_connect("/ws/live") as ws:            # the tail streams the flood without crashing
        ws.send_text("ping")
        msg = ws.receive_json()
    assert msg["state"]["off_lab"] == 0 and msg["state"]["contained"] is True
