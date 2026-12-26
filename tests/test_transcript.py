"""#11: signed, tamper-evident run transcript (tools/transcript.py).

A LOCAL ed25519 keypair (first-use; private key gitignored) signs a run's canonical ledger;
`verify <run_id>` recomputes the ledger READ-ONLY from the store and checks the signature, so any
post-hoc change to the stored record (events / reports / run status -- the containment wire included)
is detectable. Scope is INTEGRITY, not operator-identity; the module is non-containment (tools/, no
LabClient/governor import, read-only store, no socket) so it needs no test_labclient allowlist entry.
"""
import json
import sqlite3
from pathlib import Path

from tools import transcript

# the store schema this module reads (mirrors bugginbaby/store.py _SCHEMA; the `reports.path` column
# holds a local filesystem path and must NOT leak into the signed ledger).
_SCHEMA = """
CREATE TABLE runs (run_id TEXT PRIMARY KEY, target TEXT NOT NULL, started_at TEXT NOT NULL,
                   finished_at TEXT, status TEXT);
CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, ts TEXT NOT NULL,
                     kind TEXT NOT NULL, agent TEXT NOT NULL, payload TEXT NOT NULL);
CREATE TABLE reports (report_id TEXT PRIMARY KEY, run_id TEXT NOT NULL, agent TEXT NOT NULL,
                      created_at TEXT NOT NULL, path TEXT NOT NULL, body TEXT NOT NULL);
"""


def _seed(data_dir: Path, run_id: str = "20261225T000000Z-abc123") -> str:
    db = data_dir / "bugginbaby.db"
    con = sqlite3.connect(db)
    con.executescript(_SCHEMA)
    con.execute("INSERT INTO runs VALUES (?,?,?,?,?)",
                (run_id, "http://172.30.0.10:3000/", "2026-12-25T00:00:00Z", "2026-12-25T00:05:00Z", "ok"))
    con.execute("INSERT INTO events (run_id, ts, kind, agent, payload) VALUES (?,?,?,?,?)",
                (run_id, "2026-12-25T00:00:01Z", "http_request", "sqli.probe",
                 json.dumps({"endpoint": "http://127.0.0.1:3002/rest/products", "status": 200})))
    con.execute("INSERT INTO events (run_id, ts, kind, agent, payload) VALUES (?,?,?,?,?)",
                (run_id, "2026-12-25T00:00:02Z", "confirmed", "attack", json.dumps({"cluster_id": "c1"})))
    con.execute("INSERT INTO reports VALUES (?,?,?,?,?,?)",
                (f"{run_id}-sqli.probe", run_id, "sqli.probe", "2026-12-25T00:00:03Z",
                 str(data_dir / "notebook" / "target" / run_id / "sqli.probe.md"),
                 json.dumps({"hypothesis": "h"})))
    con.commit()
    con.close()
    return run_id


def test_sign_then_verify_ok(tmp_path):
    rid = _seed(tmp_path)
    rec = transcript.sign_run(str(tmp_path), rid)
    assert rec and rec["run_id"] == rid and rec["alg"] == "ed25519"
    assert transcript.verify_run(str(tmp_path), rid)["status"] == "ok"


def test_tamper_event_payload_is_detected(tmp_path):
    rid = _seed(tmp_path)
    transcript.sign_run(str(tmp_path), rid)
    con = sqlite3.connect(tmp_path / "bugginbaby.db")  # flip a recorded status 200 -> 500 after signing
    con.execute("UPDATE events SET payload=? WHERE kind='http_request'",
                (json.dumps({"endpoint": "http://127.0.0.1:3002/rest/products", "status": 500}),))
    con.commit()
    con.close()
    assert transcript.verify_run(str(tmp_path), rid)["status"] == "tampered"


def test_tamper_run_status_is_detected(tmp_path):
    rid = _seed(tmp_path)
    transcript.sign_run(str(tmp_path), rid)
    con = sqlite3.connect(tmp_path / "bugginbaby.db")
    con.execute("UPDATE runs SET status='refused' WHERE run_id=?", (rid,))
    con.commit()
    con.close()
    assert transcript.verify_run(str(tmp_path), rid)["status"] == "tampered"


def test_unsigned_run_reports_unsigned(tmp_path):
    rid = _seed(tmp_path)
    assert transcript.verify_run(str(tmp_path), rid)["status"] == "unsigned"


def test_unknown_run(tmp_path):
    _seed(tmp_path)
    assert transcript.verify_run(str(tmp_path), "no-such-run")["status"] == "unknown"
    assert transcript.sign_run(str(tmp_path), "no-such-run") is None


def test_keypair_first_use_then_reused(tmp_path):
    rid = _seed(tmp_path)
    priv_p, pub_p = (Path(p) for p in transcript.keypair_paths(str(tmp_path)))
    assert not priv_p.exists() and not pub_p.exists()           # nothing until first use
    r1 = transcript.sign_run(str(tmp_path), rid)
    assert priv_p.exists() and pub_p.exists()                   # generated first-use
    pub_before = pub_p.read_bytes()
    r2 = transcript.sign_run(str(tmp_path), rid)
    assert pub_p.read_bytes() == pub_before and r1["pubkey"] == r2["pubkey"]   # same key reused


def test_canonical_ledger_excludes_local_fs_path(tmp_path):
    rid = _seed(tmp_path)
    led = transcript.canonical_ledger(str(tmp_path / "bugginbaby.db"), rid)
    assert led is not None and led["reports"]
    assert all("path" not in r for r in led["reports"])         # the fs path is not a ledger field
    assert b"notebook" not in transcript.canonical_bytes(led)   # ... and never reaches the signed bytes


def test_cli_sign_and_verify_exit_codes(tmp_path):
    rid = _seed(tmp_path)
    assert transcript.main(["verify", rid, "--data", str(tmp_path)]) == 1   # unsigned
    assert transcript.main(["sign", rid, "--data", str(tmp_path)]) == 0
    assert transcript.main(["verify", rid, "--data", str(tmp_path)]) == 0   # ok
    assert transcript.main(["verify", "ghost", "--data", str(tmp_path)]) == 2   # unknown run


# --- auto-sign (#15): watch / sign_pending over finished runs -------------------------

def _ensure_db(data_dir: Path) -> Path:
    db = data_dir / "bugginbaby.db"
    if not db.exists():
        con = sqlite3.connect(db)
        con.executescript(_SCHEMA)
        con.commit()
        con.close()
    return db


def _add_run(data_dir: Path, run_id: str, finished: bool = True) -> str:
    _ensure_db(data_dir)
    con = sqlite3.connect(data_dir / "bugginbaby.db")
    con.execute("INSERT INTO runs VALUES (?,?,?,?,?)",
                (run_id, "http://172.30.0.10:3000/", "2026-12-26T00:00:00Z",
                 ("2026-12-26T00:05:00Z" if finished else None), ("ok" if finished else None)))
    con.execute("INSERT INTO events (run_id, ts, kind, agent, payload) VALUES (?,?,?,?,?)",
                (run_id, "2026-12-26T00:00:01Z", "http_request", "a",
                 json.dumps({"endpoint": "http://127.0.0.1:3002/x", "status": 200})))
    con.commit()
    con.close()
    return run_id


def test_sign_pending_signs_finished_unsigned_runs(tmp_path):
    a = _add_run(tmp_path, "20261226T000000Z-aaa111", finished=True)
    b = _add_run(tmp_path, "20261226T000000Z-bbb222", finished=True)
    c = _add_run(tmp_path, "20261226T000000Z-ccc333", finished=False)   # still running -> finished_at NULL
    signed = transcript.sign_pending(str(tmp_path), quiescence=0.0)
    assert set(signed) == {a, b}
    assert transcript.verify_run(str(tmp_path), a)["status"] == "ok"
    assert transcript.verify_run(str(tmp_path), b)["status"] == "ok"
    assert transcript.verify_run(str(tmp_path), c)["status"] == "unsigned"   # unfinished run is left alone


def test_sign_pending_is_idempotent(tmp_path):
    a = _add_run(tmp_path, "20261226T000000Z-aaa111", finished=True)
    assert transcript.sign_pending(str(tmp_path), quiescence=0.0) == [a]
    assert transcript.sign_pending(str(tmp_path), quiescence=0.0) == []      # already signed -> nothing to do


def test_watch_once_processes_pending(tmp_path):
    a = _add_run(tmp_path, "20261226T000000Z-aaa111", finished=True)
    transcript.watch(str(tmp_path), once=True, quiescence=0.0)              # one pass, no sleep loop
    assert transcript.verify_run(str(tmp_path), a)["status"] == "ok"


def test_sign_pending_waits_for_quiescence(tmp_path):
    """#17: a finished run whose latest event is RECENT (confer/attack may still be appending to the same
    run_id) is NOT sealed; only a settled run is -- preventing a premature swarm-end seal that the later
    phases would invalidate (verify -> 'tampered')."""
    import datetime as _dt
    a = _add_run(tmp_path, "20261226T000000Z-ddd444", finished=True)
    con = sqlite3.connect(tmp_path / "bugginbaby.db")                       # bump its latest event to NOW
    con.execute("UPDATE events SET ts=? WHERE run_id=?", (_dt.datetime.now(_dt.UTC).isoformat(), a))
    con.commit()
    con.close()
    assert transcript.sign_pending(str(tmp_path), quiescence=3600) == []    # recent event -> not settled -> skip
    assert transcript.verify_run(str(tmp_path), a)["status"] == "unsigned"
    assert transcript.sign_pending(str(tmp_path), quiescence=0.0) == [a]     # 0-window -> settled -> sealed
    assert transcript.verify_run(str(tmp_path), a)["status"] == "ok"
