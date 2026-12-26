"""The lab-mode app server (bugginbaby/app/server.py, M-APP steps 6-7).

One loopback FastAPI app: it reuses the read-only review API, serves the Launch target list (lab-only),
rejects non-lab launches, and streams the live feed (with the off-lab containment guard) over a websocket.
Tests drive it with fastapi's TestClient over a fixture store (no real pipeline spawn, no network).
"""
import asyncio
import sqlite3

import pytest
from fastapi.testclient import TestClient

from bugginbaby.app import launch, server
from tests.review_fixture import build_fixture


@pytest.fixture
def client(tmp_path):
    asyncio.run(build_fixture(tmp_path))
    lab = tmp_path / "lab_targets.yaml"
    lab.write_text("targets:\n  - name: Juice Shop (lab)\n    url: http://172.30.0.10:3000/\n"
                   "  - name: Bogus (public)\n    url: http://8.8.8.8/\n", encoding="utf-8")
    app = server.create_app(data_dir=tmp_path, lab_targets_path=lab)
    return TestClient(app)


def test_static_shell_is_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "BugginBaby" in r.text and "Launch" in r.text and "Live" in r.text
    assert client.get("/app.js").status_code == 200 and client.get("/app.css").status_code == 200


def test_review_api_is_reused_read_only(client):
    targets = client.get("/api/targets").json()["targets"]
    assert targets
    rid = client.get("/api/runs", params={"target": targets[0]["target"]}).json()["runs"][0]["run_id"]
    bundle = client.get(f"/api/run/{rid}").json()
    assert "overview" in bundle and "findings" in bundle


def test_launch_targets_are_lab_only(client):
    """The dropdown lists only targets that validate as lab targets — the bogus public one is dropped."""
    targets = client.get("/api/launch/targets").json()["targets"]
    urls = [t["url"] for t in targets]
    assert "http://172.30.0.10:3000/" in urls
    assert "http://8.8.8.8/" not in urls                      # out-of-subnet target is filtered out


def test_launch_rejects_non_lab_target(client, monkeypatch):
    monkeypatch.setattr(launch.subprocess, "Popen",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not spawn")))
    r = client.post("/api/launch", json={"target": "http://8.8.8.8/"})
    assert r.status_code == 400 and "reject" in r.json()["detail"].lower()


def test_launch_spawns_governed_pipeline_for_lab_target(client, monkeypatch):
    seen = {}
    monkeypatch.setattr(launch, "launch_run",
                        lambda target, **k: seen.update(target=target) or {"pid": 999, "cmd": ["swarm"]})
    monkeypatch.setattr(server, "_await_new_run", lambda *a, **k: "newrun-1234")   # no real poll/sleep
    r = client.post("/api/launch", json={"target": "http://172.30.0.10:3000/"})
    assert r.status_code == 200 and r.json()["launched"] is True
    assert seen["target"] == "http://172.30.0.10:3000/" and r.json()["run_id"] == "newrun-1234"


def test_ws_live_streams_feed_and_containment_guard(client):
    with client.websocket_connect("/ws/live") as ws:
        ws.send_text("ping")
        msg = ws.receive_json()
    assert msg["run_id"] is not None
    assert msg["events"] and all("text" in e and "sev" in e for e in msg["events"])
    assert msg["state"]["off_lab"] == 0 and msg["state"]["contained"] is True   # fixture is sealed


# --- run lifecycle (B2): recent-runs list + STOP, adding no authority beyond our own children ---

class _FakeProc:
    def __init__(self, pid):
        self.pid, self._alive = pid, True

    def poll(self):
        return None if self._alive else 0

    def terminate(self):
        self._alive = False


def test_recent_runs_lists_store_runs_with_status(client):
    runs = client.get("/api/runs/recent").json()["runs"]
    assert runs, "the fixture store has runs"
    assert all({"run_id", "target", "status", "stoppable"} <= set(r) for r in runs)
    assert all(r["stoppable"] is False for r in runs)         # not launched by this app -> not stoppable


def test_stop_refuses_a_run_this_app_did_not_launch(client):
    r = client.post("/api/stop", json={"run_id": "not-ours-1234"})
    assert r.status_code == 404                               # no authority over foreign processes


def test_ui_wires_the_lifecycle_endpoints(client):
    js = client.get("/app.js").text
    assert "/api/runs/recent" in js and "/api/stop" in js     # recent-runs panel + STOP are wired
    assert "Recent runs" in client.get("/").text


# --- run config (B): roster + request budget on the launch surface (both validated) ---

def test_launch_config_lists_rosters_and_budget(client):
    cfg = client.get("/api/launch/targets").json()
    assert cfg["rosters"] and all({"name", "path"} <= set(r) for r in cfg["rosters"])
    assert 1 <= cfg["default_budget"] <= cfg["max_budget"]


def test_launch_forwards_roster_and_budget(client, monkeypatch):
    seen = {}
    monkeypatch.setattr(launch, "launch_run",
                        lambda target, **k: seen.update(k, target=target) or {"pid": 11, "cmd": []})
    monkeypatch.setattr(server, "_await_new_run", lambda *a, **k: "run-cfg-1")
    roster = client.get("/api/launch/targets").json()["rosters"][0]["path"]
    r = client.post("/api/launch", json={"target": "http://172.30.0.10:3000/", "roster": roster,
                                         "max_requests": 7})
    assert r.status_code == 200
    assert seen["roster"] == roster and seen["max_requests"] == 7


def test_launch_rejects_an_unregistered_roster(client, monkeypatch):
    monkeypatch.setattr(launch.subprocess, "Popen",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not spawn")))
    r = client.post("/api/launch", json={"target": "http://172.30.0.10:3000/", "roster": "config/evil.yaml"})
    assert r.status_code == 400 and "roster" in r.json()["detail"].lower()


def test_launch_clamps_an_out_of_range_budget(client, monkeypatch):
    seen = {}
    monkeypatch.setattr(launch, "launch_run", lambda target, **k: seen.update(k) or {"pid": 12, "cmd": []})
    monkeypatch.setattr(server, "_await_new_run", lambda *a, **k: "run-clamp")
    client.post("/api/launch", json={"target": "http://172.30.0.10:3000/", "max_requests": 9999})
    assert 1 <= seen["max_requests"] <= 50                     # clamped into the allowed band


def test_ui_wires_the_findings_loop(client):
    js = client.get("/app.js").text
    assert "/review/?run=" in js and "view=findings" in js     # launch -> live -> findings loop is wired


def test_stop_terminates_a_run_this_app_launched(client, monkeypatch):
    launch._RUNNING.clear()
    proc = _FakeProc(5150)
    monkeypatch.setattr(launch.subprocess, "Popen", lambda *a, **k: proc)   # real launch_run registers it
    monkeypatch.setattr(server, "_await_new_run", lambda *a, **k: "run-stop-1")
    client.post("/api/launch", json={"target": "http://172.30.0.10:3000/"})
    r = client.post("/api/stop", json={"run_id": "run-stop-1"})
    assert r.status_code == 200 and r.json()["stopped"] is True
    assert launch.is_running(5150) is False


def test_ws_live_guard_goes_red_on_offlab(client, tmp_path):
    con = sqlite3.connect(str(tmp_path / "bugginbaby.db"))
    rid = con.execute("SELECT run_id FROM runs ORDER BY rowid DESC LIMIT 1").fetchone()[0]
    con.execute("INSERT INTO events(run_id,ts,kind,agent,payload) VALUES(?,?,?,?,?)",
                (rid, "t", "http_request", "x", '{"endpoint": "http://8.8.8.8/"}'))
    con.commit(); con.close()
    with client.websocket_connect("/ws/live") as ws:
        ws.send_text("ping")
        msg = ws.receive_json()
    assert msg["state"]["off_lab"] == 1 and msg["state"]["contained"] is False


# --- 9_021: the read-only containment ledger (per-run request wire, off-lab flagged) ---

def test_run_wire_ledger_is_served_read_only(client):
    rid = client.get("/api/runs/recent").json()["runs"][0]["run_id"]
    led = client.get(f"/api/run/{rid}/wire").json()
    assert led["run_id"] == rid and led["contained"] is True and led["off_lab"] == 0   # fixture is sealed
    assert isinstance(led["requests"], list)
    assert all({"seq", "endpoint", "status", "off_lab"} <= set(r) for r in led["requests"])


def test_ui_wires_the_containment_ledger(client):
    js = client.get("/app.js").text
    assert "/wire" in js          # the Live view's containment-ledger panel fetches the per-run wire
    assert "Containment ledger" in client.get("/").text


# --- #15: signed-transcript status surfaced in the app ---

def test_run_signature_status_served_read_only(client, tmp_path):
    rid = client.get("/api/runs/recent").json()["runs"][0]["run_id"]
    assert client.get(f"/api/run/{rid}/signature").json()["signed"] is False   # unsigned yet
    from tools import transcript
    transcript.sign_run(str(tmp_path), rid)                                     # the watcher signs it
    st = client.get(f"/api/run/{rid}/signature").json()
    assert st["signed"] is True and st["alg"] == "ed25519"


def test_recent_runs_carry_signed_flag(client):
    runs = client.get("/api/runs/recent").json()["runs"]
    assert runs and all("signed" in r for r in runs)


def test_ui_surfaces_signature_badge(client):
    assert "run-sig" in client.get("/app.js").text   # recent-runs rows render a signed/unsigned badge


# --- 9_019 / 9_020: named-vs-grounded collision view + why-inconclusive (the 9_005 emit) ---

def test_run_surfaces_served_read_only(client, tmp_path):
    rid = client.get("/api/runs/recent").json()["runs"][0]["run_id"]
    con = sqlite3.connect(str(tmp_path / "bugginbaby.db"))
    con.execute("INSERT INTO events(run_id,ts,kind,agent,payload) VALUES(?,?,?,?,?)",
                (rid, "t", "confirmed", "lab_executor",
                 '{"named_surfaces": ["/ftp"], "grounded_surfaces": ["/ftp"], "downgrade_reasons": []}'))
    con.commit(); con.close()
    body = client.get(f"/api/run/{rid}/surfaces").json()
    assert body["run_id"] == rid and isinstance(body["verdicts"], list)
    assert any(v["named_surfaces"] == ["/ftp"] and v["collisions"] == [] for v in body["verdicts"])


def test_ui_wires_the_surface_view(client):
    js = client.get("/app.js").text
    assert "/surfaces" in js       # the Live view's named-vs-grounded panel fetches the per-run surfaces
    assert "Verdict surfaces" in client.get("/").text
