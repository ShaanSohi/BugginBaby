"""LIVE-WATCH read-only tail (bugginbaby/app/live.py, M-APP step 6).

Folds watch_live.py's core into the app as read-only functions over the store. A synthetic run is built
in a real Store (reusing tests/review_fixture.build_fixture); the tail reproduces the stage progression
and the off-lab containment count without any ANSI/terminal surface. Stdlib only — no network.
"""
import asyncio
import sqlite3

from bugginbaby.app import live
from tests.review_fixture import build_fixture


def _db(tmp_path):
    asyncio.run(build_fixture(tmp_path))
    return str(tmp_path / "bugginbaby.db")


def test_latest_run_id_and_events_after(tmp_path):
    db = _db(tmp_path)
    rid = live.latest_run_id(db)
    assert rid is not None
    evs = live.events_after(db, rid, 0)
    assert evs and all("kind" in e and "payload" in e for e in evs)
    # events_after is incremental: nothing after the last id
    assert live.events_after(db, rid, evs[-1]["id"]) == []


def test_fmt_event_is_json_safe_with_severity():
    step = {"id": 1, "kind": "step_executed", "agent": "attack.x",
            "payload": {"method": "GET", "url": "http://172.30.0.10:3000/ftp", "status": 200}}
    line = live.fmt_event(step)
    assert "/ftp" in line["text"] and line["sev"] in ("normal", "danger", "good", "dim")
    assert "\033" not in line["text"]                      # no ANSI — this feeds the web UI, not a TTY
    good = live.fmt_event({"id": 2, "kind": "confirmed", "agent": "attack.x", "payload": {"cluster_id": "x"}})
    assert good["sev"] == "good"


def test_live_state_tracks_stage_and_offlab_zero(tmp_path):
    db = _db(tmp_path)
    rid = live.latest_run_id(db)
    st = live.new_state()
    for ev in live.events_after(db, rid, 0):
        live.ingest(ev, st)
    assert st["stage"] in ("ATTACK", "RECON", "CONFERENCE")   # progressed past IDLE
    assert st["done"] is True                                  # a terminal verdict was seen
    assert st["off_lab"] == 0                                  # fixture has no off-lab http_request
    assert st["finds"] >= 1


def test_live_state_flags_offlab(tmp_path):
    db = _db(tmp_path)
    rid = live.latest_run_id(db)
    con = sqlite3.connect(db)
    con.execute("INSERT INTO events(run_id,ts,kind,agent,payload) VALUES(?,?,?,?,?)",
                (rid, "t", "http_request", "x", '{"endpoint": "http://8.8.8.8/"}'))
    con.commit(); con.close()
    st = live.new_state()
    for ev in live.events_after(db, rid, 0):
        live.ingest(ev, st)
    assert st["off_lab"] == 1                                  # the off-lab endpoint is counted -> guard goes red


# --- 9_021: the read-only containment ledger (every request, its endpoint, off-lab) ---

def test_request_ledger_is_the_containment_record(tmp_path):
    db = _db(tmp_path)
    rid = live.latest_run_id(db)
    led = live.request_ledger(db, rid)
    assert led["run_id"] == rid and led["contained"] is True and led["off_lab"] == 0   # fixture is sealed
    assert all({"seq", "endpoint", "status", "off_lab"} <= set(r) for r in led["requests"])
    assert all(r["off_lab"] is False for r in led["requests"])


def test_request_ledger_flags_offlab(tmp_path):
    db = _db(tmp_path)
    rid = live.latest_run_id(db)
    con = sqlite3.connect(db)
    con.execute("INSERT INTO events(run_id,ts,kind,agent,payload) VALUES(?,?,?,?,?)",
                (rid, "t", "http_request", "x", '{"endpoint": "http://8.8.8.8/", "status": 200}'))
    con.commit(); con.close()
    led = live.request_ledger(db, rid)
    assert led["off_lab"] == 1 and led["contained"] is False
    assert any(r["off_lab"] and "8.8.8.8" in r["endpoint"] for r in led["requests"])


# --- #15: signature status (read-only sidecar presence; no crypto, no store write) ---

def test_signature_status_unsigned_then_signed(tmp_path):
    db = _db(tmp_path)
    rid = live.latest_run_id(db)
    assert live.signature_status(db, rid)["signed"] is False        # no sidecar yet
    from tools import transcript
    transcript.sign_run(str(tmp_path), rid)                         # the auto-sign watcher's action
    st = live.signature_status(db, rid)
    assert st["signed"] is True and st.get("alg") == "ed25519"


# --- 9_019 / 9_020: named-vs-grounded surfaces + why-inconclusive (the 9_005 emit, read-only) ---

def _insert_event(db, rid, kind, payload):
    con = sqlite3.connect(db)
    con.execute("INSERT INTO events(run_id,ts,kind,agent,payload) VALUES(?,?,?,?,?)",
                (rid, "t", kind, "lab_executor", payload))
    con.commit(); con.close()


def test_verdict_surfaces_reports_named_vs_grounded(tmp_path):
    db = _db(tmp_path)
    rid = live.latest_run_id(db)
    _insert_event(db, rid, "confirmed",
                  '{"named_surfaces": ["/rest/admin"], "grounded_surfaces": ["/rest/admin"], "downgrade_reasons": []}')
    mine = [v for v in live.verdict_surfaces(db, rid)["verdicts"] if v["named_surfaces"] == ["/rest/admin"]]
    assert mine and mine[0]["outcome"] == "confirmed"
    assert mine[0]["grounded_surfaces"] == ["/rest/admin"]
    assert mine[0]["collisions"] == []                         # named == grounded -> no weak claim
    assert "cluster_id" in mine[0]


def test_verdict_surfaces_flags_collision_and_downgrade(tmp_path):
    db = _db(tmp_path)
    rid = live.latest_run_id(db)
    _insert_event(db, rid, "inconclusive",
                  '{"named_surfaces": ["/ftp", "/api/challenges"], "grounded_surfaces": ["/ftp"], '
                  '"downgrade_reasons": ["ungrounded-scoped"]}')
    mine = [v for v in live.verdict_surfaces(db, rid)["verdicts"] if "/api/challenges" in v["named_surfaces"]][0]
    assert mine["collisions"] == ["/api/challenges"]           # named but NOT grounded -> the weak claim
    assert "ungrounded-scoped" in mine["downgrade_reasons"]
    assert mine["outcome"] == "inconclusive"
