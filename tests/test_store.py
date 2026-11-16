import asyncio
import json
import sqlite3

import frontmatter
import pytest

from bugginbaby.store import Store

pytestmark = pytest.mark.anyio

REPORT = {
    "target": "http://172.30.0.10:3000/", "vuln_class": "broken_access_control", "persona": "insider",
    "confidence": 0.6, "model": "m", "hypothesis": "GET /api/Users/{id} returns other users' records",
    "reasoning": "The SPA bundle references /api/Users/ with numeric ids ...",
    "observed_evidence": ["main.js references /api/Users/", "/api/Users returned 401"],
    "suggested_test": "Authenticate as user A, request /api/Users/<B's id>",
    "affected_endpoints": ["/api/Users/{id}"], "recon_summary": "status 200, express",
}
SECTIONS = ["## Hypothesis", "## Reasoning", "## Observed Evidence", "## Suggested Test",
            "## Affected Endpoints", "## Recon Summary"]

# The M2 store's schema, frozen verbatim: the replay contract the async store must keep.
M2_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (run_id TEXT PRIMARY KEY, target TEXT NOT NULL, started_at TEXT NOT NULL,
                                 finished_at TEXT, status TEXT);
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL REFERENCES runs,
                                   ts TEXT NOT NULL, kind TEXT NOT NULL, agent TEXT NOT NULL, payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reports (report_id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs,
                                    agent TEXT NOT NULL, created_at TEXT NOT NULL, path TEXT NOT NULL, body TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS events_run ON events(run_id, id);
"""


async def test_event_stream_append_only_and_ordered(tmp_path):
    s = await Store.open(tmp_path)
    run = await s.start_run("http://172.30.0.10:3000/")
    await s.event(run, "a", "agent1", x=1)
    await s.event(run, "b", "agent1", nested={"y": [1, 2]})
    events = await s.events(run)
    assert [e["kind"] for e in events] == ["a", "b"]
    assert events[1]["payload"] == {"nested": {"y": [1, 2]}}
    assert events[0]["id"] < events[1]["id"] and events[0]["ts"] <= events[1]["ts"]
    assert all(e["agent"] == "agent1" and e["run_id"] == run for e in events)
    await s.close()


async def test_events_isolated_per_run(tmp_path):
    s = await Store.open(tmp_path)
    r1, r2 = await s.start_run("t"), await s.start_run("t")
    await s.event(r1, "only-r1", "a")
    assert await s.events(r2) == []
    await s.close()


async def test_report_markdown_roundtrip(tmp_path):
    s = await Store.open(tmp_path)
    run = await s.start_run(REPORT["target"])
    path = await s.save_report(run, "broken_access_control.insider", REPORT)
    assert path.is_relative_to(tmp_path / "notebook")
    post = frontmatter.load(path)
    for key in ("vuln_class", "persona", "confidence", "model", "target"):
        assert post[key] == REPORT[key]
    assert post["run_id"] == run and post["agent"] == "broken_access_control.insider"
    assert post["report_id"] and post["created_at"]
    for header in SECTIONS:
        assert header in post.content
    assert "- main.js references /api/Users/" in post.content
    assert (await s.reports(run))[0]["hypothesis"] == REPORT["hypothesis"]
    await s.close()


async def test_runs_cumulative_per_target(tmp_path):
    s = await Store.open(tmp_path)
    a, b = await s.start_run("t1"), await s.start_run("t1")
    await s.start_run("t2")
    await s.finish_run(a, "ok")
    assert {r["run_id"] for r in await s.runs("t1")} == {a, b}
    assert next(r for r in await s.runs("t1") if r["run_id"] == a)["status"] == "ok"
    await s.close()
    again = await Store.open(tmp_path)
    assert await again.runs("t1")  # persisted across instances
    await again.close()


@pytest.mark.parametrize("agent", ["../evil", "a/b", "a\\b", "", "x y"])
async def test_report_agent_name_cannot_escape_notebook(tmp_path, agent):
    s = await Store.open(tmp_path)
    with pytest.raises(ValueError):
        await s.save_report(await s.start_run("t"), agent, REPORT)
    await s.close()


# --- the M2 -> M3 contract -------------------------------------------------------

def _write_m2_db(path):
    """Exactly what the M2 sync store wrote: its schema, then rows the way it inserted them."""
    c = sqlite3.connect(path, isolation_level=None)
    c.execute("PRAGMA journal_mode=WAL")
    c.executescript(M2_SCHEMA)
    c.execute("INSERT INTO runs (run_id, target, started_at) VALUES (?, ?, ?)",
              ("20261103T214108Z-9c3e3c", "http://172.30.0.10:3000/", "2026-11-03T21:41:08.000001+00:00"))
    c.execute("UPDATE runs SET finished_at = ?, status = ? WHERE run_id = ?",
              ("2026-11-03T21:43:25.000001+00:00", "ok", "20261103T214108Z-9c3e3c"))
    for i, (kind, payload) in enumerate([("run_started", {"target": "http://172.30.0.10:3000/"}),
                                         ("http_request", {"endpoint": "http://127.0.0.1:3000/", "status": 200}),
                                         ("run_finished", {"status": "ok"})]):
        c.execute("INSERT INTO events (run_id, ts, kind, agent, payload) VALUES (?, ?, ?, ?, ?)",
                  ("20261103T214108Z-9c3e3c", f"2026-11-03T21:41:0{i}.000000+00:00", kind,
                   "broken_access_control.insider", json.dumps(payload)))
    c.execute("INSERT INTO reports VALUES (?, ?, ?, ?, ?, ?)",
              ("20261103T214108Z-9c3e3c-broken_access_control.insider", "20261103T214108Z-9c3e3c",
               "broken_access_control.insider", "2026-11-03T21:43:24.588700+00:00", "x.md", json.dumps(REPORT)))
    c.close()


async def test_reads_m2_written_db(tmp_path):
    _write_m2_db(tmp_path / "bugginbaby.db")
    s = await Store.open(tmp_path)
    run = "20261103T214108Z-9c3e3c"
    events = await s.events(run)
    assert [e["kind"] for e in events] == ["run_started", "http_request", "run_finished"]
    assert events[1] == {"id": 2, "run_id": run, "ts": "2026-11-03T21:41:01.000000+00:00", "kind": "http_request",
                         "agent": "broken_access_control.insider",
                         "payload": {"endpoint": "http://127.0.0.1:3000/", "status": 200}}
    assert (await s.runs("http://172.30.0.10:3000/"))[0]["status"] == "ok"
    assert await s.reports(run) == [REPORT]
    await s.event(run, "appended_by_m3", "x")                   # and it keeps appending in order
    assert [e["id"] for e in await s.events(run)] == [1, 2, 3, 4]
    await s.close()


async def test_schema_byte_identical_to_m2(tmp_path):
    m2 = tmp_path / "m2"
    m2.mkdir()
    _write_m2_db(m2 / "bugginbaby.db")
    s = await Store.open(tmp_path / "m3")
    await s.close()

    def schema(db):
        c = sqlite3.connect(db)
        rows = c.execute("SELECT type, name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
        c.close()
        return rows
    assert schema(tmp_path / "m3" / "bugginbaby.db") == schema(m2 / "bugginbaby.db")


async def test_concurrent_writers(tmp_path):
    """6 agents writing at once through one store: nothing lost, ids strictly increasing,
    each agent's own events stay in the order it wrote them."""
    s = await Store.open(tmp_path)
    run = await s.start_run("t")

    async def agent(a):
        for i in range(50):
            await s.event(run, "tick", f"agent{a}", i=i)

    await asyncio.gather(*(agent(a) for a in range(6)))
    events = await s.events(run)
    assert len(events) == 300
    ids = [e["id"] for e in events]
    assert ids == sorted(ids) and len(set(ids)) == 300
    for a in range(6):
        assert [e["payload"]["i"] for e in events if e["agent"] == f"agent{a}"] == list(range(50))
    await s.close()


async def test_close_is_idempotent(tmp_path):
    s = await Store.open(tmp_path)
    await s.close()
    await s.close()


async def test_open_sets_busy_timeout_for_cross_process_writers(tmp_path):
    """M6: under WAL one writer serializes; without a busy_timeout a second OS process gets an immediate
    SQLITE_BUSY. open() must set a positive wait so cross-process writers queue instead of erroring."""
    s = await Store.open(tmp_path)
    try:
        rows = await s._exec("PRAGMA busy_timeout")
        assert rows[0][0] >= 1000   # a real wait, not SQLite's default of 0
    finally:
        await s.close()


async def test_save_report_is_idempotent_on_rerun(tmp_path):
    """L9: re-saving the same (run_id, agent) — e.g. re-running `attack` — must update the row in place, not
    crash on the duplicate primary key (leaving the .md mirror ahead of the DB)."""
    s = await Store.open(tmp_path)
    try:
        run_id = await s.start_run("http://172.30.0.10:3000/")
        t = "http://172.30.0.10:3000/"
        await s.save_report(run_id, "attack.x", {"target": t, "outcome": "refuted", "v": 1})
        await s.save_report(run_id, "attack.x", {"target": t, "outcome": "confirmed", "v": 2})  # must not raise
        reps = await s.reports(run_id)
        assert len(reps) == 1 and reps[0]["outcome"] == "confirmed" and reps[0]["v"] == 2
    finally:
        await s.close()


async def test_reports_returns_deterministic_insertion_order(tmp_path):
    """M5: reports() must return reports in a deterministic (insertion) order so `confs[-1]` is always the
    LATEST conference report — a re-confer must not let the attack pick a stale plan."""
    t = "http://172.30.0.10:3000/"
    s = await Store.open(tmp_path)
    try:
        run_id = await s.start_run(t)
        await s.save_report(run_id, "conference.aaa", {"target": t, "model": "conference", "ranked": [], "n": 1})
        await s.save_report(run_id, "conference.bbb", {"target": t, "model": "conference", "ranked": [], "n": 2})
        confs = [r for r in await s.reports(run_id) if r.get("model") == "conference"]
        assert [c["n"] for c in confs] == [1, 2] and confs[-1]["n"] == 2   # latest conference report is last
    finally:
        await s.close()
