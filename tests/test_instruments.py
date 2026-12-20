"""Tests for the read-only measurement instruments (tools/instruments.py, FH5 ⚡ 2A).

A synthetic sqlite store mirrors the real schema so the reads are deterministic. The dry_run test imports the
CURRENT working-tree bar functions read-only and asserts the offline replay reproduces that bar's verdict.
"""
import json
import sqlite3

import pytest

from tools import instruments as ins

SHELL = ('<!doctype html><html><head><title>OWASP Juice Shop</title>'
         '<script src="main.js"></script></head><body><app-root></app-root></body></html>')


@pytest.fixture
def db(tmp_path):
    p = tmp_path / "store.db"
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE runs(run_id TEXT, target TEXT, started_at TEXT, finished_at TEXT, status TEXT)")
    c.execute("CREATE TABLE reports(report_id INTEGER PRIMARY KEY, run_id TEXT, agent TEXT, created_at TEXT, path TEXT, body TEXT)")
    c.execute("CREATE TABLE events(id INTEGER PRIMARY KEY, run_id TEXT, ts TEXT, kind TEXT, agent TEXT, payload TEXT)")

    def run(rid, target="http://172.30.0.10:3000/"):
        c.execute("INSERT INTO runs VALUES(?,?,?,?,?)", (rid, target, "t", "t", "ok"))

    def report(rid, agent, body):
        c.execute("INSERT INTO reports(run_id,agent,created_at,path,body) VALUES(?,?,?,?,?)",
                  (rid, agent, "t", "p", json.dumps(body)))

    def event(rid, kind, payload):
        c.execute("INSERT INTO events(run_id,ts,kind,agent,payload) VALUES(?,?,?,?,?)",
                  (rid, "t", kind, "lab_executor", json.dumps(payload)))

    # RUN A: one grounding-only confirmed + one inconclusive; recon found /ftp (used) and /metrics (NOT used)
    run("A")
    report("A", "ideator.x", {"vuln_class": "bac", "persona": "insider",
            "observed_evidence": ["GET /ftp -> 200 text/html listing", "GET /metrics -> 200 text/plain",
                                  "GET /api/Users -> 401 json"]})
    event("A", "confirmed", {"corroborated": None, "low_confidence": True, "impact_grade": "critical",
                             "reason": "reviewer confirmed (code-check uncorroborated) [low-confidence]"})
    event("A", "inconclusive", {"corroborated": None, "low_confidence": None, "reason": "driver yielded"})
    for url, st in [("http://172.30.0.10:3000/ftp", 200), ("http://172.30.0.10:3000/ftp", 200),
                    ("http://172.30.0.10:3000/api/Challenges", 200)]:
        event("A", "step_executed", {"url": url, "status": st, "endpoint": "http://127.0.0.1:3000/"})
    for _ in range(3):
        event("A", "http_request", {"endpoint": "http://127.0.0.1:3000/"})

    # RUN B: all inconclusive, off-lab clean
    run("B")
    report("B", "ideator.y", {"vuln_class": "bac", "observed_evidence": ["GET /ftp -> 200 text/html listing"]})
    event("B", "inconclusive", {"corroborated": None, "reason": "request cap reached"})
    event("B", "http_request", {"endpoint": "http://127.0.0.1:3000/"})
    c.commit()
    c.close()
    return str(p)


def test_aggregate_runs_rates_and_ratio(db):
    c = ins._con(db)
    agg = ins.aggregate_runs(c, ["A", "B"])
    assert agg["n_runs"] == 2 and agg["confirmed_runs"] == 1
    assert agg["confirm_rate"] == 0.5
    assert agg["total_confirms"] == 1 and agg["grounding_only_confirms"] == 1
    assert agg["corroborated_confirms"] == 0 and agg["corroborated_ratio"] == 0.0
    assert agg["off_lab_total"] == 0
    assert len(agg["confirm_rate_wilson95"]) == 2


def test_utilization_gap(db):
    c = ins._con(db)
    g = ins.utilization_gap(c, "A")
    assert "/ftp" in g["recon_real_200s"] and "/metrics" in g["recon_real_200s"]  # /api/Users is 401, excluded
    assert "/ftp" in g["attacked"] and "/ftp" in g["productive"]                   # GET /ftp 200, first touch
    assert "/metrics" not in g["attacked"]                                          # recon found it, driver never used it
    assert g["productive_rate"] == 0.5                                              # 1 of 2 real-200s productively used


def test_confirm_postmortem_contrast(db):
    c = ins._con(db)
    pm = ins.confirm_postmortem(c, "A", ["B"])
    # A reached /api/Challenges which B never did
    assert any("/api/challenges" in s for s in pm["surfaces_only_the_confirm_reached"])
    assert pm["confirm_reason"] and "confirmed" in pm["confirm_reason"]


def test_dry_run_reproduces_current_bar(db):
    """dry_run replays through the CURRENT working-tree bar. A confirm grounded on a 403 denial body vs on a
    SPA-shell body: on main's bar (shell excluded, 401/403 NOT excluded) the 403 confirm stands, the shell
    confirm downgrades. Reproduces the live-bar verdict deterministically, offline."""
    c0 = sqlite3.connect(db)
    def report(rid, agent, body):
        c0.execute("INSERT INTO reports(run_id,agent,created_at,path,body) VALUES(?,?,?,?,?)",
                   (rid, agent, "t", "p", json.dumps(body)))
    c0.execute("INSERT INTO runs VALUES('D','http://172.30.0.10:3000/','t','t','ok')")
    report("D", "attack.denial", {"outcome": "confirmed", "impact_grade": "critical",
            "success_signal": "GET /ftp/package.json.bak -> 403 Only .md and .pdf files are allowed",
            "evidence": [{"url": "http://172.30.0.10:3000/ftp/package.json.bak", "status": 403,
                          "snippet": "Error Only .md and .pdf files are allowed OWASP",
                          "reviewer_decision": "confirmed", "basis": ["Only .md and .pdf files are allowed OWASP"]}]})
    report("D", "attack.shell", {"outcome": "confirmed", "impact_grade": "critical",
            "success_signal": "the file contents are disclosed",
            "evidence": [{"url": "http://172.30.0.10:3000/", "status": 200, "snippet": SHELL,
                          "reviewer_decision": "continue", "basis": []},
                         {"url": "http://172.30.0.10:3000/etc/passwd", "status": 200, "snippet": SHELL,
                          "reviewer_decision": "confirmed", "basis": ["OWASP Juice Shop disclosed"]}]})
    c0.commit(); c0.close()
    c = ins._con(db)
    res = {r["cluster"]: r["replayed"] for r in ins.dry_run(c, "D")}
    assert res["attack.denial"].startswith("confirmed")        # main's bar does NOT exclude 403 -> still confirms
    assert res["attack.shell"].startswith("inconclusive")      # shell excluded across 2 paths -> ungrounded
