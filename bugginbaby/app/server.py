"""The lab-mode app server (M-APP): one loopback FastAPI app serving LAUNCH, LIVE-WATCH and REVIEW.

Containment: this process is READ-ONLY on the store (via review.data.ReviewData + app.live, sqlite mode=ro)
and imports NO LabClient/governor — exactly like review/app.py. The only authority it exercises is
app.launch.launch_run, which SPAWNS the existing governed pipeline as a separate subprocess (the governor in
the child is the real gate); it validates the target is a lab target first (defense in depth) and rejects any
non-lab target. The live websocket is client-driven (the browser pings; the server tails the store and
replies) so no asyncio import is needed here. Binds 127.0.0.1 only.
"""
import os
import sys
import time
from pathlib import Path

import yaml
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from bugginbaby.app import launch, live
from bugginbaby.review import views
from bugginbaby.review.data import ReviewData

STATIC = Path(__file__).parent / "static"
REVIEW_STATIC = Path(__file__).resolve().parents[1] / "review" / "static"
DEFAULT_ROSTER = "config/roster.yaml"
DEFAULT_BUDGET, MAX_BUDGET = 25, 50   # recon request budget (--max-requests); user value clamped to [1, MAX]
_POLL_TRIES, _POLL_DELAY = 25, 0.2    # bounded wait for the child to register its run_id (~5s)


def _resource(rel: str) -> Path:
    """Resolve a bundled resource: under sys._MEIPASS when frozen (PyInstaller), else relative to CWD."""
    base = Path(getattr(sys, "_MEIPASS", "")) if getattr(sys, "frozen", False) else Path.cwd()
    return base / rel


class LaunchBody(BaseModel):
    target: str
    roster: str | None = None
    max_requests: int | None = None


class StopBody(BaseModel):
    run_id: str


def _rosters() -> list[dict]:
    """The registered roster YAMLs (config/*roster*.yaml). The launch surface offers ONLY these — a chosen
    roster is validated against this set, so no arbitrary --roster path reaches the spawned subprocess."""
    cfg = _resource("config")
    return [{"name": p.stem, "path": f"config/{p.name}"} for p in sorted(Path(cfg).glob("*roster*.yaml"))]


def _lab_targets(path: Path) -> list[dict]:
    """The Launch dropdown: entries from the lab-targets YAML that VALIDATE as lab targets (defense in
    depth — an out-of-subnet or malformed entry is dropped, never offered)."""
    if not Path(path).exists():
        return []
    doc = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    out = []
    for t in doc.get("targets", []):
        url = (t or {}).get("url", "")
        try:
            launch.validate_lab_target(url)
        except launch.NotALabTarget:
            continue
        out.append({"name": (t or {}).get("name", url), "url": url})
    return out


def _await_new_run(data_dir, before, tries=_POLL_TRIES, delay=_POLL_DELAY):
    """Bounded poll for a run newer than `before` (the child calls store.start_run at startup). Read-only."""
    db = str(Path(data_dir) / "bugginbaby.db")
    for _ in range(tries):
        rid = live.latest_run_id(db)
        if rid and rid != before:
            return rid
        time.sleep(delay)
    return None


def create_app(data_dir=None, lab_targets_path=None) -> FastAPI:
    data_dir = Path(data_dir or os.environ.get("BUGGINBABY_DATA", "data"))
    lab_targets_path = Path(lab_targets_path or _resource("config/lab_targets.yaml"))
    db = str(data_dir / "bugginbaby.db")
    app = FastAPI(title="BugginBaby — lab mode")
    launched: dict[str, int] = {}     # run_id -> pid of children THIS app spawned (for status + STOP)

    # --- REVIEW: reuse the read-only review API (so the embedded review SPA at /review works) ---
    def _bundle(run_id: str):
        with ReviewData(data_dir) as rd:
            run = rd.run(run_id)
            if not run:
                return None
            events, reports = rd.events(run_id), rd.reports(run_id)
            return {"targets": rd.targets(), "runs": rd.runs(run["target"]),
                    "overview": views.run_overview(run, events, reports),
                    "replay": views.replay(events, reports), "findings": views.findings_board(reports),
                    "transcript": views.transcript(reports), "attacks": views.attacks_log(reports),
                    "analysis": views.analysis(events, reports)}

    @app.get("/api/targets")
    def api_targets():
        with ReviewData(data_dir) as rd:
            return {"targets": rd.targets()}

    @app.get("/api/runs")
    def api_runs(target: str):
        with ReviewData(data_dir) as rd:
            return {"runs": rd.runs(target)}

    @app.get("/api/run/{run_id}")
    def api_run(run_id: str):
        bundle = _bundle(run_id)
        if bundle is None:
            raise HTTPException(status_code=404, detail="unknown run")
        return bundle

    @app.get("/api/run/{run_id}/wire")
    def api_run_wire(run_id: str):
        """9_021: the read-only containment ledger for a run -- every target request (the LabClient wire),
        its endpoint, status, and off-lab flag. Reads the store read-only (live.request_ledger); the off-lab
        total is the run's containment record (0 == sealed)."""
        return live.request_ledger(db, run_id)

    @app.get("/api/run/{run_id}/surfaces")
    def api_run_surfaces(run_id: str):
        """9_019/9_020: read-only named-vs-grounded surfaces per terminal verdict (the 9_005 emit) -- which
        surfaces the signal CLAIMED, which actually GROUNDED, the collisions, and why a confirm was downgraded.
        live.verdict_surfaces reads the store read-only."""
        return live.verdict_surfaces(db, run_id)

    @app.get("/api/run/{run_id}/signature")
    def api_run_signature(run_id: str):
        """#15: the run's signature status (read-only sidecar presence). `signed` flips False->True once the
        auto-sign watcher signs the finished run; the cryptographic verify is the tools.transcript CLI."""
        return live.signature_status(db, run_id)

    # --- LAUNCH ---
    @app.get("/api/launch/targets")
    def api_launch_targets():
        return {"targets": _lab_targets(lab_targets_path), "rosters": _rosters(),
                "default_budget": DEFAULT_BUDGET, "max_budget": MAX_BUDGET, "field_enabled": False}

    @app.post("/api/launch")
    def api_launch(body: LaunchBody):
        """Validate the target is a lab target + the run config, spawn the governed pipeline as a subprocess,
        return the run_id. Rejects any non-lab target or unregistered roster BEFORE spawning (defense in depth;
        the governor is the real gate). The request budget is clamped into [1, MAX_BUDGET]."""
        roster = body.roster if body.roster is not None else DEFAULT_ROSTER
        if roster not in {r["path"] for r in _rosters()}:
            raise HTTPException(status_code=400, detail=f"unknown roster: {roster}")
        budget = DEFAULT_BUDGET if body.max_requests is None else max(1, min(int(body.max_requests), MAX_BUDGET))
        before = live.latest_run_id(db)
        try:
            result = launch.launch_run(body.target, roster=roster, max_requests=budget, cwd=Path.cwd())
        except launch.NotALabTarget as e:
            raise HTTPException(status_code=400, detail=f"rejected non-lab target: {e}")
        run_id = _await_new_run(data_dir, before)
        if run_id:
            launched[run_id] = result.get("pid")
        return {"launched": True, "target": body.target, "pid": result.get("pid"), "run_id": run_id,
                "roster": roster, "max_requests": budget}

    # --- RUN LIFECYCLE: recent-runs list (status) + STOP. Reads the store; STOP only ends our own child ---
    @app.get("/api/runs/recent")
    def api_runs_recent(limit: int = 12):
        n = max(1, min(int(limit), 50))
        ok, rows = live.safe_query(
            db, "SELECT run_id, target, started_at, finished_at, status FROM runs ORDER BY rowid DESC LIMIT ?",
            (n,))
        out = []
        for r in (rows or []):
            pid = launched.get(r["run_id"])
            running = pid is not None and launch.is_running(pid)
            out.append({"run_id": r["run_id"], "target": r["target"], "started_at": r["started_at"],
                        "finished_at": r["finished_at"],
                        "status": "running" if running else (r["status"] or ("done" if r["finished_at"] else "")),
                        "stoppable": running,
                        "signed": live.signature_status(db, r["run_id"])["signed"]})   # #15 auto-sign status
        return {"runs": out}

    @app.post("/api/stop")
    def api_stop(body: StopBody):
        """STOP a run THIS app launched (terminate its subprocess). 404 for any run it did not launch — the
        app has no authority over foreign processes; stopping ends only our own child."""
        pid = launched.get(body.run_id)
        if pid is None:
            raise HTTPException(status_code=404, detail="not a run this app launched")
        return {"stopped": launch.terminate_run(pid), "run_id": body.run_id}

    # --- LIVE-WATCH (client-driven websocket; read-only tail) ---
    @app.websocket("/ws/live")
    async def ws_live(ws: WebSocket):
        await ws.accept()
        run_id, state = None, live.new_state()
        try:
            while True:
                await ws.receive_text()                 # the browser pings to request an update
                rid = live.latest_run_id(db)
                if rid != run_id:                        # a new (or first) run -> reset the tail
                    run_id, state = rid, live.new_state()
                if run_id is None:
                    await ws.send_json({"run_id": None, "events": [], "state": None})
                    continue
                lines = []
                for ev in live.events_after(db, run_id, state["last_id"]):
                    live.ingest(ev, state)
                    lines.append(live.fmt_event(ev))
                await ws.send_json({"run_id": run_id, "events": lines, "state": live.snapshot(state, run_id)})
        except WebSocketDisconnect:
            return

    # --- static: review SPA at /review, the app shell at / (the / mount must be last) ---
    if REVIEW_STATIC.exists():
        app.mount("/review", StaticFiles(directory=str(REVIEW_STATIC), html=True), name="review")
    app.mount("/", StaticFiles(directory=str(STATIC), html=True), name="app")
    return app


app = create_app()
