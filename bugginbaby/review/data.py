"""Read-only access to a persisted run store, for the Review UI.

Opens the store's SQLite file in read-only mode (sqlite3, no network surface, already on the
structural allowlist) and returns plain dicts. It never writes. The async write path lives in
bugginbaby.store; this is the read mirror the UI needs without pulling in aiosqlite/asyncio.
"""
import json
import sqlite3
from pathlib import Path


class ReviewData:
    """A read-only view of one data directory's store. Use as a context manager."""

    def __init__(self, data_dir: str | Path):
        self.data_dir = Path(data_dir)
        db = self.data_dir / "bugginbaby.db"
        if not db.exists():
            raise FileNotFoundError(f"no store at {db}")
        # read-only URI connection: the UI can never write the run data it reviews
        self._conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
        self._conn.row_factory = sqlite3.Row

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "ReviewData":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def _rows(self, sql: str, *args) -> list[sqlite3.Row]:
        return list(self._conn.execute(sql, args))

    def targets(self) -> list[dict]:
        """Every target that has runs, newest activity first, with run counts."""
        rows = self._rows(
            "SELECT target, COUNT(*) AS runs, MAX(started_at) AS last_run_at "
            "FROM runs GROUP BY target ORDER BY last_run_at DESC")
        return [dict(r) for r in rows]

    def runs(self, target: str) -> list[dict]:
        """Runs for one target, newest first."""
        return [dict(r) for r in self._rows(
            "SELECT run_id, target, started_at, finished_at, status FROM runs "
            "WHERE target = ? ORDER BY started_at DESC", target)]

    def run(self, run_id: str) -> dict | None:
        rows = self._rows("SELECT run_id, target, started_at, finished_at, status FROM runs WHERE run_id = ?", run_id)
        return dict(rows[0]) if rows else None

    def events(self, run_id: str) -> list[dict]:
        """The ordered event stream for a run (the replay spine); payload parsed to a dict."""
        out = []
        for r in self._rows("SELECT id, ts, kind, agent, payload FROM events WHERE run_id = ? ORDER BY id", run_id):
            d = dict(r)
            try:
                d["payload"] = json.loads(d["payload"])
            except (TypeError, json.JSONDecodeError):
                d["payload"] = {}
            out.append(d)
        return out

    def reports(self, run_id: str) -> list[dict]:
        """The persisted report bodies (ideator findings, the conference report, attack reports)."""
        out = []
        for r in self._rows("SELECT agent, created_at, body FROM reports WHERE run_id = ? ORDER BY created_at", run_id):
            try:
                body = json.loads(r["body"])
            except (TypeError, json.JSONDecodeError):
                continue
            body.setdefault("agent", r["agent"])
            body.setdefault("created_at", r["created_at"])
            out.append(body)
        return out
