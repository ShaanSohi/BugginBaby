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


@pytest.fixture(autouse=True)
def _close_instrument_connections(monkeypatch):
    """Own the lifecycle of every read-only connection a test opens via ins._con, closing each at
    teardown so none is garbage-collected unclosed (9_022 / issue #1)."""
    opened = []
    real_con = ins._con

    def tracking(db=ins.DB):
        c = real_con(db)
        opened.append(c)
        return c

    monkeypatch.setattr(ins, "_con", tracking)
    yield
    for c in opened:
        try:
            c.close()
        except Exception:
            pass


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

    # RUN A extras for 2C reads: llm calls/errors, a confirmed attack report, a conference plan set
    for _ in range(4):
        c.execute("INSERT INTO events(run_id,ts,kind,agent,payload) VALUES('A','t','llm_call','attack_reviewer','{}')")
    for _ in range(2):
        c.execute("INSERT INTO events(run_id,ts,kind,agent,payload) VALUES('A','t','llm_call','attack_pair','{}')")
    c.execute("INSERT INTO events(run_id,ts,kind,agent,payload) VALUES('A','t','llm_error','attack_reviewer','{}')")
    report("A", "attack.bac", {"outcome": "confirmed",
            "evidence": [{"url": "http://172.30.0.10:3000/ftp", "status": 200, "reviewer_decision": "confirmed",
                          "basis": ["listing"]}]})
    report("A", "conf.1", {"vuln_class": None, "plans": [
        {"cluster_id": "bac", "success_signal": "GET /ftp/x.bak -> 403 Only .md allowed"},      # none (observation)
        {"cluster_id": "auth", "success_signal": "a 401 -> 200 transition after login"}]})      # transition

    # a denial-grounded confirmed report on A (401) — for fp_by_class
    report("A", "attack.denial", {"outcome": "confirmed",
            "evidence": [{"url": "http://172.30.0.10:3000/api/Users", "status": 401, "reviewer_decision": "confirmed",
                          "basis": ["no auth"]}]})

    # RUN B: all inconclusive, no attack steps (driver never reached a surface)
    run("B")
    report("B", "ideator.y", {"vuln_class": "bac", "observed_evidence": ["GET /ftp -> 200 text/html listing"]})
    event("B", "inconclusive", {"corroborated": None, "reason": "request cap reached"})
    event("B", "http_request", {"endpoint": "http://127.0.0.1:3000/"})

    # RUN C: inconclusive but the driver productively reached /ftp 200 -> surfaced_unconfirmed
    run("C")
    report("C", "ideator.z", {"vuln_class": "bac", "observed_evidence": ["GET /ftp -> 200 text/html listing"]})
    event("C", "inconclusive", {"corroborated": None, "reason": "driver yielded"})
    event("C", "step_executed", {"url": "http://172.30.0.10:3000/ftp", "status": 200, "endpoint": "http://127.0.0.1:3000/"})

    # RUN F: for floor_reason + groundedness_lint
    run("F")
    report("F", "ideator.q", {"vuln_class": "bac", "hypothesis": "The ftp directory exposes backup files without authentication",
                              "observed_evidence": ["GET /ftp -> 200 listing backup files"]})
    report("F", "ideator.r", {"vuln_class": "xss", "hypothesis": "completely unrelated speculative claim regarding sessions",
                              "observed_evidence": ["GET /ftp -> 200 listing"]})   # low groundedness
    report("F", "conference.f", {"vuln_class": None, "plans": [], "ranked": [
        {"cluster_id": "xss", "likelihood": 0.15, "judgment": {"support": "no",
         "rebuttal_answer": "no reflected sink observed", "what_would_make_it_real": "a reflected script execution"}},
        {"cluster_id": "bac", "likelihood": 0.59, "judgment": {"support": "partial"}}]})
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


def test_2c_inconclusive_reasons(db):
    c = ins._con(db)
    assert ins.inconclusive_reasons(c, "A")["gave_up_early"] == 1   # "driver yielded", not all-walls
    assert ins.inconclusive_reasons(c, "B")["looped_to_cap"] == 1   # "request cap reached"


def test_2c_requests_to_first_real_200(db):
    c = ins._con(db)
    assert ins.requests_to_first_real_200(c, "A")["requests_to_first_real_200"] == 1   # /ftp 200 is step 1


def test_2c_malformed_output_rate(db):
    c = ins._con(db)
    m = ins.malformed_output_rate(c, "A")
    assert m["total_calls"] == 6 and m["total_errors"] == 1
    assert m["by_role"]["attack_reviewer"] == {"calls": 4, "errors": 1}


def test_2c_recon_stability_jaccard(db):
    c = ins._con(db)
    # A real-200s = {/ftp, /metrics}; B = {/ftp} -> Jaccard 1/2
    assert ins.recon_stability(c, ["A", "B"])["mean_pairwise_jaccard"] == 0.5


def test_2c_confirmable_surface_catalog(db):
    c = ins._con(db)
    cat = ins.confirmable_surface_catalog(c, ["A", "B"])["confirmable_surfaces"]
    assert cat.get("/ftp") == 1   # /ftp confirmed in run A


def test_tp_class_coverage_groups_and_flags_thin(db):
    """9_009/9_008: the corpus's confirmable surfaces grouped into TP classes, with thin (under-covered)
    classes flagged -- the classes where a '0 TP loss' replay can hide a live-only regression."""
    c = ins._con(db)
    cov = ins.tp_class_coverage(c, ["A", "B"])
    assert "directory-listing" in cov["by_class"]            # /ftp confirmed -> directory-listing
    assert cov["by_class"]["directory-listing"]["surfaces"] >= 1
    assert "directory-listing" in cov["thin_classes"]        # one surface/one confirm -> not trustworthy


def test_2c_signal_contract(db):
    c = ins._con(db)
    sc = ins.signal_contract(c, ["A"])
    assert sc["by_primitive"]["transition"] == 1 and sc["by_primitive"]["none"] == 1
    assert sc["grounding_only_fraction"] == 0.5


def test_fh6_fp_by_class(db):
    c = ins._con(db)
    fp = ins.fp_by_class(c, ["A"])
    assert fp["by_class"]["real"] == 1 and fp["by_class"]["denial"] == 1   # /ftp 200 real + /api/Users 401 denial
    assert fp["false_positive_confirms"] == 1                              # the denial confirm is a FP


def test_fh6_surfaced_unconfirmed_label(db):
    c = ins._con(db)
    assert ins.surfaced_unconfirmed(c, "A")["label"] == "confirmed"
    assert ins.surfaced_unconfirmed(c, "B")["label"] == "found_nothing"          # no productive step
    assert ins.surfaced_unconfirmed(c, "C")["label"] == "surfaced_unconfirmed"   # productive /ftp 200, no confirm


def test_fh6_bottleneck_readout(db):
    c = ins._con(db)
    assert ins.bottleneck_readout(c, "A")["bottleneck"] == "confirmed"
    assert ins.bottleneck_readout(c, "B")["bottleneck"] == "driver_didnt_reach"  # real-200 exists, never reached


def test_fh6_never_reached_real_200_rate(db):
    c = ins._con(db)
    r = ins.never_reached_real_200_rate(c, ["A", "B"])   # A reached /ftp; B never attacked
    assert r["never_reached_real_200"] == 1 and r["rate"] == 0.5


def test_fh6_scorecard_composes(db):
    c = ins._con(db)
    s = ins.scorecard(c, ["A", "B", "C"])
    assert s["n_runs"] == 3 and s["off_lab_total"] == 0
    assert s["corroborated_confirms"] == 0 and s["false_positive_confirms"] == 1
    assert "confirm_rate_wilson95" in s and s["grounding_only_signal_fraction"] is not None


def test_fh5_floor_reason(db):
    c = ins._con(db)
    fr = ins.floor_reason(c, "F")["floored_clusters"]
    assert len(fr) == 1 and fr[0]["cluster"] == "xss" and "reflected" in fr[0]["rebuttal_answer"]


def test_fh5_groundedness_lint(db):
    c = ins._con(db)
    g = ins.groundedness_lint(c, "F")
    assert g["mean_groundedness"] is not None and g["mean_groundedness"] > 0
    assert any(w["agent"] == "ideator.r" for w in g["weak"])   # unrelated claim -> ~0 groundedness


def test_fh5_evidence_freshness(db):
    c = ins._con(db)
    f = ins.evidence_freshness(c, "A")
    assert f["freshness"] is not None and 0.0 <= f["freshness"] <= 1.0


def test_fh6_check_gate():
    base = {"corroborated_confirms": 1, "false_positive_confirms": 1, "off_lab_total": 0}
    assert ins.check_gate({"corroborated_confirms": 1, "false_positive_confirms": 1, "off_lab_total": 0}, base)["passed"]
    assert not ins.check_gate({"corroborated_confirms": 0, "false_positive_confirms": 1, "off_lab_total": 0}, base)["passed"]  # corroborated dropped
    assert not ins.check_gate({"corroborated_confirms": 1, "false_positive_confirms": 2, "off_lab_total": 0}, base)["passed"]  # FP rose
    assert not ins.check_gate({"corroborated_confirms": 1, "false_positive_confirms": 1, "off_lab_total": 3}, base)["passed"]  # off-lab


def test_dry_run_reproduces_current_bar(db):
    """dry_run replays through the CURRENT working-tree bar. A confirm grounded on a 403 denial body vs on a
    SPA-shell body: on the REVIEWED bar (shell excluded AND 401/403 excluded via Fix A) BOTH the 403-denial
    confirm and the shell confirm downgrade to inconclusive. Reproduces the live-bar verdict deterministically,
    offline. (Updated 2026-12-22 when Fix A landed: pre-Fix-A main left the 403 confirm standing; the reviewed
    bar excludes the denial body, so it is now ungrounded — this test tracks the CURRENT bar, so the expectation
    moved with it. night-bugfix's own Fix-A tests assert the same exclusion directly.)"""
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
    assert res["attack.denial"].startswith("inconclusive")     # Fix A excludes the 403 denial body -> ungrounded
    assert res["attack.shell"].startswith("inconclusive")      # shell excluded across 2 paths -> ungrounded


def test_fh6_dry_run_diff_quantifies_fixA(db):
    """6_003: dry_run_diff compares the LIVE bar against the Fix-A-simulated bar. With Fix A now MERGED, the live
    bar already excludes 401/403 denial bodies, so the 403-denial confirm is inconclusive under BOTH — no flip
    remains. The empty flip-set now CONFIRMS the fix is live (a Fix-A revert would resurface the flip and fail
    this). Pre-merge (Fix A held) this asserted the flip existed; updated 2026-12-22 when Fix A landed."""
    c0 = sqlite3.connect(db)
    def report(rid, agent, body):
        c0.execute("INSERT INTO reports(run_id,agent,created_at,path,body) VALUES(?,?,?,?,?)",
                   (rid, agent, "t", "p", json.dumps(body)))
    c0.execute("INSERT INTO runs VALUES('E','http://172.30.0.10:3000/','t','t','ok')")
    report("E", "attack.denial", {"outcome": "confirmed", "success_signal": "a 403 only .md allowed",
            "evidence": [{"url": "http://172.30.0.10:3000/ftp/x.bak", "status": 403,
                          "snippet": "Error Only .md and .pdf files are allowed OWASP",
                          "reviewer_decision": "confirmed", "basis": ["Only .md and .pdf files are allowed OWASP"]}]})
    c0.commit(); c0.close()
    c = ins._con(db)
    diff = ins.dry_run_diff(c, ["E"])
    # Fix A is live in the merged bar -> the real bar already excludes the 403 denial -> nothing left to flip.
    assert not diff["confirms_flipped_to_inconclusive_under_fixA"]


def test_p4_utilization_flags_terminated_on_confirm(db):
    """P4: utilization_gap marks a run that reached a confirm so a low productive_rate on it can be read as
    'found it and correctly stopped', not 'wasted the surfaces'. A conflates the two without this flag."""
    c = ins._con(db)
    assert ins.utilization_gap(c, "A")["terminated_on_confirm"] is True   # A has a 'confirmed' event
    assert ins.utilization_gap(c, "C")["terminated_on_confirm"] is False  # C only ever inconclusive


def test_p4_scorecard_unconfirmed_productive_rate(db):
    """P4: the scorecard's driver north-star must not be dragged down by runs that confirmed-and-stopped.
    mean_productive_rate stays (A=0.5, C=1.0 -> 0.75); mean_productive_rate_unconfirmed averages only the
    runs where exploration was actually the goal (C alone -> 1.0)."""
    c = ins._con(db)
    s = ins.scorecard(c, ["A", "C"])
    assert s["mean_productive_rate"] == 0.75               # unchanged: both runs, as before
    assert s["mean_productive_rate_unconfirmed"] == 1.0    # C only; A excluded (terminated on confirm)
    assert s["n_unconfirmed_runs"] == 1


def _one_confirm_run(db, rid, cluster, signal, url, status, snippet, basis):
    c0 = sqlite3.connect(db)
    c0.execute("INSERT INTO runs VALUES(?,?,?,?,?)", (rid, "http://172.30.0.10:3000/", "t", "t", "ok"))
    c0.execute("INSERT INTO reports(run_id,agent,created_at,path,body) VALUES(?,?,?,?,?)",
               (rid, cluster, "t", "p", json.dumps({"outcome": "confirmed", "success_signal": signal,
                "evidence": [{"url": url, "status": status, "snippet": snippet,
                              "reviewer_decision": "confirmed", "basis": basis}]})))
    c0.commit(); c0.close()


def test_fh7_confirm_quality_grades_by_grounding(db):
    """7_006: grade each confirm by the body it grounded on — real-200 (1.0) > soft-error-200 (0.5) >
    denial/shell (0.0). The honest north-star for confirm QUALITY while corroborated is pinned at 0."""
    _one_confirm_run(db, "Qr", "attack.real", "GET /ftp -> 200 listing",
                     "http://172.30.0.10:3000/ftp", 200, "<title>listing directory /ftp</title> legal.md readme.pdf", ["listing"])
    _one_confirm_run(db, "Qs", "attack.soft", "GET /ftp/x.bak -> 200 disclosed",
                     "http://172.30.0.10:3000/ftp/x.bak", 200, "Error Only .md and .pdf files are allowed OWASP", ["Only"])
    _one_confirm_run(db, "Qd", "attack.denial", "a 401 unauthorized",
                     "http://172.30.0.10:3000/api/Users", 401, "unauthorized", ["no auth"])
    c = ins._con(db)
    q = ins.confirm_quality(c, ["Qr", "Qs", "Qd"])
    grades = {d["cluster"]: d["grade"] for d in q["detail"]}
    assert grades["attack.real"] == "real"
    assert grades["attack.soft"] == "soft_error"       # 200 status but an error body
    assert grades["attack.denial"] == "denial"
    assert q["mean_quality"] == round((1.0 + 0.5 + 0.0) / 3, 3)


def test_fh7_signal_evidence_lint_flags_overclaim(db):
    """7_007: read-only L3 detector — flag a confirm whose success_signal names a resource the grounded
    evidence does not actually show. Pure diagnostic; changes NO verdict."""
    _one_confirm_run(db, "Ro", "attack.overclaim", "GET /ftp/package.json.bak -> 200 disclosed",
                     "http://172.30.0.10:3000/ftp", 200, "<title>listing directory /ftp</title> legal.md", ["listing"])
    _one_confirm_run(db, "Rc", "attack.clean", "GET /ftp/legal.md -> 200 contents",
                     "http://172.30.0.10:3000/ftp/legal.md", 200, "legal notice text here", ["legal"])
    c = ins._con(db)
    lint = ins.signal_evidence_lint(c, ["Ro", "Rc"])
    flagged = {d["cluster"] for d in lint["overclaims"]}
    assert "attack.overclaim" in flagged      # signal names package.json.bak; evidence is the /ftp listing
    assert "attack.clean" not in flagged       # signal names legal.md; evidence url IS /ftp/legal.md


def test_fh7_scorecard_spread(db):
    """7_017: the scorecard surfaces the SPREAD of productive_rate (min/max/stdev), not just the mean, so a lucky
    high run can't masquerade as a uniform win. A=0.5, B=0.0, C=1.0 -> min 0.0, max 1.0, population stdev ~0.408."""
    c = ins._con(db)
    sp = ins.scorecard(c, ["A", "B", "C"])["productive_rate_spread"]
    assert sp["min"] == 0.0 and sp["max"] == 1.0
    assert sp["stdev"] == round((((0.5 - 0.5) ** 2 + (0.0 - 0.5) ** 2 + (1.0 - 0.5) ** 2) / 3) ** 0.5, 3)


def test_fh7_scorecard_ledger_and_trend(db, tmp_path):
    """7_008: persist each run's scorecard to a JSONL ledger and read it back as a trend series, so
    productive_rate / corroborated / FP are tracked across nights, not re-derived each time."""
    c = ins._con(db)
    led = str(tmp_path / "ledger.jsonl")
    assert ins.scorecard_trend(led)["n"] == 0                      # no file yet
    ins.scorecard_ledger_append(led, "night-1", ins.scorecard(c, ["A", "B"]))
    ins.scorecard_ledger_append(led, "night-2", ins.scorecard(c, ["A", "C"]))
    t = ins.scorecard_trend(led)
    assert t["n"] == 2
    assert [row["label"] for row in t["series"]] == ["night-1", "night-2"]
    assert "mean_productive_rate" in t["series"][0] and "corroborated_confirms" in t["series"][0]


def test_fh7_productive_by_cluster(db):
    """7_002: utilization attributed per CLUSTER from the attack reports, so a confirmed cluster's unused
    surfaces don't drag a sibling. Run A: recon {/ftp,/metrics}; attack.bac hit /ftp 200, attack.denial only 401."""
    c = ins._con(db)
    rates = {x["cluster"]: x["productive_rate"] for x in ins.productive_by_cluster(c, "A")["by_cluster"]}
    assert rates["attack.bac"] == 0.5      # /ftp 200 of {/ftp,/metrics}
    assert rates["attack.denial"] == 0.0   # 401 is not a real 200


def test_fh7_denial_pivot_efficacy(db):
    """7_003: did the lever's denial-pivot steer PAY OFF — after a denial_pivot off a wall, did the driver then
    GET-200 a surface it was steered toward? Measures effect, not just that the steer fired."""
    c0 = sqlite3.connect(db)
    c0.execute("INSERT INTO runs VALUES('P','http://172.30.0.10:3000/','t','t','ok')")
    c0.execute("INSERT INTO reports(run_id,agent,created_at,path,body) VALUES('P','ideator.p','t','p',?)",
               (json.dumps({"vuln_class": "bac", "observed_evidence": ["GET /ftp -> 200 listing"]}),))

    def ev(kind, payload):
        c0.execute("INSERT INTO events(run_id,ts,kind,agent,payload) VALUES('P','t',?,'lab_executor',?)",
                   (kind, json.dumps(payload)))
    ev("step_executed", {"url": "http://172.30.0.10:3000/api/Users", "status": 401})   # the wall
    ev("driver_steered", {"steer": "denial_pivot", "streak": 2, "unvisited": ["/ftp"]})  # pivot
    ev("step_executed", {"url": "http://172.30.0.10:3000/ftp", "status": 200})          # paid off
    ev("driver_steered", {"steer": "denial_pivot", "streak": 2, "unvisited": ["/metrics"]})  # never reached
    c0.commit(); c0.close()
    c = ins._con(db)
    e = ins.denial_pivot_efficacy(c, "P")
    assert e["denial_pivots_fired"] == 2
    assert e["pivots_reached_a_real_200"] == 1     # only the /ftp pivot was followed by a real 200
    assert e["efficacy"] == 0.5


def test_fh7_clock_cut_section():
    """7_018: render the protect-order status from a checklist and list what was cut — a generated end-state,
    not hand-maintained."""
    r = ins.clock_cut_section([("safeguards + off-lab 0", True), ("report exists", True), ("P2 full test", False)])
    assert r["cut"] == ["P2 full test"] and r["all_done"] is False
    assert "❌ CUT" in r["table"] and "✅ done" in r["table"]


def test_fh6_denial_signal_lint(db):
    """6_016: flag planner success_signals that define a DENIAL (401/403, 'only .md allowed') as the success
    condition — the upstream cause of the denial-FP class (E2/M2). A transition signal (-> 200) is NOT flagged."""
    c = ins._con(db)
    out = ins.denial_signal_lint(c, ["A"])        # A's conf.1: one 403-defined signal + one 401->200 transition
    assert out["denial_signals"] == 1             # only the 403-as-success signal, not the 401->200 transition
    assert any("403" in f["success_signal"] for f in out["flagged"])


def test_fh6_signal_preflight(db):
    """6_005: pre-run signal quality check — grounding-only fraction + denial-defined signals -> a go/review
    verdict, so a low-ceiling signal set is caught BEFORE a run burns a pipeline."""
    c = ins._con(db)
    pf = ins.signal_preflight(c, ["A"])
    assert "grounding_only_fraction" in pf and pf["denial_signals"] == 1
    assert pf["verdict"] == "review"              # A has a denial-defined signal -> review
