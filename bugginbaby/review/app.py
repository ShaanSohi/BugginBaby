"""The Review UI server — inbound, loopback-only. Serves the operator's browser on 127.0.0.1 and
the read-only shaped views of persisted runs. Makes NO outbound request to any target and imports
no LabClient/governor; orthogonal to the outbound-to-target containment invariant (see NIGHT_REPORT).
The fastapi/uvicorn imports are whitelisted for THIS file only in test_labclient.py's PER_FILE."""
import os
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

from bugginbaby.review.data import ReviewData
from bugginbaby.review import views

DATA_DIR = Path(os.environ.get("BUGGINBABY_DATA", "data"))
STATIC = Path(__file__).parent / "static"
app = FastAPI(title="BugginBaby review")


def _bundle(run_id: str):
    with ReviewData(DATA_DIR) as rd:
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
    with ReviewData(DATA_DIR) as rd:
        return {"targets": rd.targets()}


@app.get("/api/runs")
def api_runs(target: str):
    with ReviewData(DATA_DIR) as rd:
        return {"runs": rd.runs(target)}


@app.get("/api/run/{run_id}")
def api_run(run_id: str):
    bundle = _bundle(run_id)
    if bundle is None:
        raise HTTPException(status_code=404, detail="unknown run")
    return bundle


app.mount("/", StaticFiles(directory=str(STATIC), html=True), name="static")


def main():
    uvicorn.run(app, host="127.0.0.1", port=8000)  # loopback ONLY — never 0.0.0.0


if __name__ == "__main__":
    main()
