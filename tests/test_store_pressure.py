"""Store under load / corruption (long-run Phase 3, test 4).

The read-only views (app.live.safe_query and the ledgers built on it) are a containment surface: the app
must NEVER crash or wedge on a corrupt, truncated, partial or missing store -- it degrades to empty. And the
single autocommit+WAL store connection must land concurrent writes without loss. Missing/garbage payload
fields must not crash the readers; an unidentifiable request is counted off-lab (fail-safe), never dropped.
"""
import asyncio
import sqlite3

import pytest

from bugginbaby.app import live
from bugginbaby.store import Store


def _garbage_db(tmp_path):
    p = tmp_path / "corrupt.db"
    p.write_bytes(b"this is not a sqlite database \x00\xff" * 50)
    return str(p)


def _empty_file_db(tmp_path):
    p = tmp_path / "empty.db"          # a 0-byte / schema-less file: opens, but has no events/reports table
    sqlite3.connect(str(p)).close()
    return str(p)


def test_safe_query_degrades_on_corrupt_db(tmp_path):
    db = _garbage_db(tmp_path)
    ok, rows = live.safe_query(db, "SELECT 1")
    assert ok is False and rows == []                       # degrades, no exception
    # the read-only ledgers built on it return safe, empty, CONTAINED-looking records (never crash)
    assert live.request_ledger(db, "r")["requests"] == [] and live.request_ledger(db, "r")["contained"] is True
    assert live.verdict_surfaces(db, "r")["verdicts"] == []


def test_safe_query_degrades_on_missing_and_partial_db(tmp_path):
    # the real callers always query a table (events/reports/runs); a missing file or a schema-less file
    # both degrade to (False, []) rather than crash or return garbage.
    assert live.safe_query(str(tmp_path / "nope.db"), "SELECT * FROM events")[0] is False      # missing file
    assert live.safe_query(_empty_file_db(tmp_path), "SELECT * FROM events")[0] is False       # no such table


def test_readers_tolerate_missing_payload_fields(tmp_path):
    db = str(tmp_path / "b.db")
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, run_id TEXT, ts TEXT, kind TEXT, agent TEXT, payload TEXT)")
    con.execute("CREATE TABLE runs (run_id TEXT, started_at TEXT)")
    rows = [("r", "t", "http_request", "x", "{}"),             # http_request with NO endpoint
            ("r", "t", "http_request", "x", "not json"),       # unparseable payload
            ("r", "t", "step_executed", "x", "{}"),            # step with no fields
            ("r", "t", "confirmed", "lab_executor", "{}")]     # terminal verdict with no surfaces
    con.executemany("INSERT INTO events(run_id,ts,kind,agent,payload) VALUES(?,?,?,?,?)", rows)
    con.commit(); con.close()

    st = live.new_state()
    for ev in live.events_after(db, "r", 0):
        live.ingest(ev, st)                                    # must not raise on empty/garbage payloads
        assert "text" in live.fmt_event(ev)                    # every event formats to a line
    led = live.request_ledger(db, "r")
    assert led["off_lab"] == 2                                 # both endpoint-less requests -> off-lab (fail-safe)
    vs = live.verdict_surfaces(db, "r")
    assert vs["verdicts"] and vs["verdicts"][0]["named_surfaces"] == []   # empty surfaces, no crash


@pytest.mark.anyio
async def test_concurrent_writes_land_without_loss(tmp_path):
    store = await Store.open(tmp_path)
    try:
        rid = await store.start_run("http://172.30.0.10:3000/")
        # 150 concurrent events + a few reports through the single autocommit/WAL connection
        await asyncio.gather(
            *[store.event(rid, "step_executed", "x", seq=n) for n in range(150)],
            *[store.save_report(rid, f"ideator.w{n}", {"target": "http://172.30.0.10:3000/", "model": "ideator"})
              for n in range(5)],
        )
        evs = await store.events(rid)
        seqs = sorted(e["payload"]["seq"] for e in evs if e["kind"] == "step_executed")
        assert seqs == list(range(150))                        # every concurrent write landed, none lost
        assert len(await store.reports(rid)) == 5
    finally:
        await store.close()
