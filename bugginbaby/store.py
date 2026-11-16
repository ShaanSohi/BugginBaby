"""The store (DESIGN §6): SQLite (queryable, replayable event stream) + Markdown notebook mirror.

Cumulative per target, run-tagged. Events are append-only and carry full fidelity — the
review UI replays a run from them. Async (aiosqlite) since M3: one shared connection per
Store serializes writes from concurrent agents. The schema and row shapes are the M2 replay
contract, unchanged (an M2-written DB reads back identically).
"""
import json
import re
import secrets
from datetime import UTC, datetime
from pathlib import Path

import aiosqlite
import frontmatter

_AGENT = re.compile(r"[a-z0-9_]+(\.[a-z0-9_]+)*")
_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (run_id TEXT PRIMARY KEY, target TEXT NOT NULL, started_at TEXT NOT NULL,
                                 finished_at TEXT, status TEXT);
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL REFERENCES runs,
                                   ts TEXT NOT NULL, kind TEXT NOT NULL, agent TEXT NOT NULL, payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reports (report_id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs,
                                    agent TEXT NOT NULL, created_at TEXT NOT NULL, path TEXT NOT NULL, body TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS events_run ON events(run_id, id);
"""
_SECTIONS = [("Hypothesis", "hypothesis"), ("Reasoning", "reasoning"), ("Observed Evidence", "observed_evidence"),
             ("Suggested Test", "suggested_test"), ("Affected Endpoints", "affected_endpoints"),
             ("Recon Summary", "recon_summary")]
_META = ("target", "vuln_class", "persona", "confidence", "model")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")


# Windows device names: a directory/file whose stem is one of these is the device,
# not a path, so mkdir(notebook/NUL/...) fails with WinError 3. Never emit one.
_WIN_RESERVED = frozenset(
    {"con", "prn", "aux", "nul"}
    | {f"com{i}" for i in range(1, 10)} | {f"lpt{i}" for i in range(1, 10)}
)


def _slug(target: str) -> str:
    # strip leading/trailing dots too: "..", "../", "..\\" must NOT survive as a
    # path-traversal component. Internal dots (IP octets) are kept.
    s = re.sub(r"[^A-Za-z0-9.]+", "_", target).strip("_.") or "target"
    if s.split(".", 1)[0].lower() in _WIN_RESERVED:  # mangle a reserved device-name stem
        s = "_" + s
    return s


class Store:
    def __init__(self, data_dir: Path, conn: aiosqlite.Connection):
        self.data_dir = Path(data_dir)
        self.notebook = self.data_dir / "notebook"
        self.db = self.data_dir / "bugginbaby.db"
        self._conn: aiosqlite.Connection | None = conn

    @classmethod
    async def open(cls, data_dir: Path) -> "Store":
        data_dir = Path(data_dir)
        (data_dir / "notebook").mkdir(parents=True, exist_ok=True)
        conn = await aiosqlite.connect(data_dir / "bugginbaby.db", isolation_level=None)  # autocommit
        conn.row_factory = aiosqlite.Row
        await conn.execute("PRAGMA journal_mode=WAL")
        # pin the busy wait explicitly: under WAL a second OS-process writer must queue, not get an immediate
        # SQLITE_BUSY. aiosqlite already defaults timeout=5.0, but state it so the guarantee can't be lost to a
        # library-default change.
        await conn.execute("PRAGMA busy_timeout=5000")
        await conn.executescript(_SCHEMA)
        return cls(data_dir, conn)

    async def close(self) -> None:
        if self._conn is not None:
            conn, self._conn = self._conn, None
            await conn.close()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        await self.close()

    async def _exec(self, sql: str, *args) -> list[aiosqlite.Row]:
        async with self._conn.execute(sql, args) as cur:
            return await cur.fetchall()

    async def start_run(self, target: str) -> str:
        run_id = f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{secrets.token_hex(3)}"
        await self._exec("INSERT INTO runs (run_id, target, started_at) VALUES (?, ?, ?)", run_id, target, _now())
        return run_id

    async def finish_run(self, run_id: str, status: str) -> None:
        await self._exec("UPDATE runs SET finished_at = ?, status = ? WHERE run_id = ?", _now(), status, run_id)

    async def runs(self, target: str) -> list[dict]:
        return [dict(r) for r in await self._exec("SELECT * FROM runs WHERE target = ? ORDER BY started_at", target)]

    async def event(self, run_id: str, kind: str, agent: str, **payload) -> None:
        await self._exec("INSERT INTO events (run_id, ts, kind, agent, payload) VALUES (?, ?, ?, ?, ?)",
                         run_id, _now(), kind, agent, json.dumps(payload, default=str))

    async def events(self, run_id: str) -> list[dict]:
        rows = await self._exec("SELECT * FROM events WHERE run_id = ? ORDER BY id", run_id)
        return [{**dict(r), "payload": json.loads(r["payload"])} for r in rows]

    async def save_report(self, run_id: str, agent: str, report: dict) -> Path:
        if not _AGENT.fullmatch(agent):  # the agent name becomes a filename: keep it inside the notebook
            raise ValueError(f"invalid agent name {agent!r}")
        report_id, created_at = f"{run_id}-{agent}", _now()
        body = []
        for title, key in _SECTIONS:
            value = report.get(key) or ""
            text = "\n".join(f"- {v}" for v in value) if isinstance(value, list) else str(value)
            body.append(f"## {title}\n\n{text or '_none_'}\n")
        post = frontmatter.Post("\n".join(body), report_id=report_id, run_id=run_id, agent=agent,
                                created_at=created_at, **{k: report.get(k) for k in _META})
        path = self.notebook / _slug(report.get("target", "")) / run_id / f"{agent}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        # DB row (the queryable source of truth) before the .md mirror; INSERT OR REPLACE so re-running a command
        # that re-saves the same report_id (e.g. `attack <run_id>` twice) updates it instead of crashing on the
        # duplicate primary key and leaving the mirror ahead of the DB.
        await self._exec("INSERT OR REPLACE INTO reports VALUES (?, ?, ?, ?, ?, ?)", report_id, run_id, agent,
                         created_at, str(path), json.dumps(report, default=str))
        path.write_text(frontmatter.dumps(post) + "\n", encoding="utf-8")
        return path

    async def reports(self, run_id: str) -> list[dict]:
        # explicit insertion order (rowid): callers rely on it — `confs[-1]` must be the LATEST conference report
        # so a re-confer can't make the attack pair pick a stale plan. Don't leave it to SQLite's default scan order.
        return [json.loads(r["body"])
                for r in await self._exec("SELECT body FROM reports WHERE run_id = ? ORDER BY rowid", run_id)]
