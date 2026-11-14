"""Tests for the Review UI read + shaping layer (bugginbaby.review). Builds a complete synthetic
run via the real Store, reads it back read-only, and asserts the display shapes."""
import pytest

from bugginbaby.review.data import ReviewData
from bugginbaby.review import views
from tests.review_fixture import build_fixture, build_minimal, TARGET

pytestmark = pytest.mark.anyio


@pytest.fixture
async def built(tmp_path):
    run_id = await build_fixture(tmp_path)
    return tmp_path, run_id


def _read(data_dir, run_id):
    with ReviewData(data_dir) as rd:
        return rd, rd.run(run_id), rd.events(run_id), rd.reports(run_id)


async def test_data_is_read_only(built):
    data_dir, run_id = built
    with ReviewData(data_dir) as rd:
        import sqlite3
        with pytest.raises(sqlite3.OperationalError):  # the UI can never mutate the run it reviews
            rd._conn.execute("INSERT INTO events (run_id, ts, kind, agent, payload) VALUES ('x','x','x','x','{}')")


async def test_targets_and_runs(built):
    data_dir, run_id = built
    with ReviewData(data_dir) as rd:
        targets = rd.targets()
        assert any(t["target"] == TARGET and t["runs"] >= 1 for t in targets)
        runs = rd.runs(TARGET)
        assert runs and runs[0]["run_id"] == run_id and runs[0]["status"] == "complete"


async def test_replay_is_ordered_telemetry_free_and_enriched(built):
    data_dir, run_id = built
    _rd, run, events, reports = _read(data_dir, run_id)
    rep = views.replay(events, reports)
    steps = rep["steps"]
    assert [s["seq"] for s in steps] == sorted(s["seq"] for s in steps)  # ordered
    assert all(s["kind"] not in ("llm_call", "http_request", "llm_error") for s in steps)  # telemetry filtered
    assert rep["phases"] == ["recon", "conference", "attack"]
    # a falsifier rebuttal carries its reasoning; a request frame titles method+path; a verdict carries impact
    assert any(s["kind"] == "rebuttal_posted" and "private object" in s["reasoning"] for s in steps)
    # a prioritizer ranking frame is enriched with its actual judgment from the transcript
    assert any(s["kind"] == "ranking_posted" and "supported by the exposed" in s["reasoning"] for s in steps)
    assert any(s["kind"] == "step_executed" and s["title"].startswith("GET /ftp") for s in steps)
    assert any(s["kind"] == "confirmed" and s["data"]["impact_grade"] == "low" for s in steps)
    # a recon finding frame is enriched from its report
    assert any(s["kind"] == "report_saved" and s["data"].get("evidence") for s in steps)


async def test_findings_board_joins_outcome_and_sorts_by_score(built):
    data_dir, run_id = built
    _rd, run, events, reports = _read(data_dir, run_id)
    board = views.findings_board(reports)["clusters"]
    scores = [c["score"] for c in board]
    assert scores == sorted(scores, reverse=True)  # highest priority first
    smc = next(c for c in board if c["cluster_id"] == "security_misconfiguration")
    assert smc["support"] == "yes" and smc["outcome"] == "confirmed" and smc["impact_grade"] == "low"
    idor = next(c for c in board if c["cluster_id"] == "broken_access_control")
    assert idor["support"] == "no" and idor["outcome"] == "refuted" and idor["score"] <= 0.15 * 0.70 + 1e-9
    assert idor["learning_value"] is not None  # the separate learning-value tag survives


async def test_transcript_grouped_by_round(built):
    data_dir, run_id = built
    _rd, run, events, reports = _read(data_dir, run_id)
    t = views.transcript(reports)
    assert t["how"] == "consensus"
    rounds = {r["round"]: r["entries"] for r in t["rounds"]}
    assert set(rounds) == {0, 1, 2}
    assert all(e["role"] == "falsifier" for e in rounds[0])  # round 0 is the falsifier's rebuttals


async def test_attacks_log_is_target_space(built):
    data_dir, run_id = built
    _rd, run, events, reports = _read(data_dir, run_id)
    atks = views.attacks_log(reports)["attacks"]
    assert {a["outcome"] for a in atks} == {"confirmed", "refuted"}
    for a in atks:
        for ev in a["evidence"]:
            assert "127.0.0.1" not in ev["url"]  # evidence is target-space, never the loopback gateway


async def test_attacks_evidence_is_target_space(built):
    """Standing invariant (was a manual smoke): every attack-evidence url points at the target
    origin and never at the loopback gateway. The review layer must never surface host-space urls."""
    data_dir, run_id = built
    _rd, run, events, reports = _read(data_dir, run_id)
    origin = TARGET.rstrip("/")  # scheme://host:port of the lab target
    urls = [ev["url"] for a in views.attacks_log(reports)["attacks"] for ev in a["evidence"]]
    assert urls, "fixture must have attack evidence to check"
    for u in urls:
        assert u.startswith(origin), f"evidence url is not target-space: {u}"
        assert "127.0.0.1" not in u and "localhost" not in u, f"evidence url leaks the loopback gateway: {u}"


async def test_overview_and_analysis(built):
    data_dir, run_id = built
    _rd, run, events, reports = _read(data_dir, run_id)
    ov = views.run_overview(run, events, reports)
    assert ov["counts"] == {"findings": 3, "clusters": 3, "plans": 2, "attacks": 2}
    assert ov["verdicts"] == {"confirmed": 1, "refuted": 1, "inconclusive": 0}
    an = views.analysis(events, reports)
    assert an["phases"]["recon"] >= 1 and an["phases"]["conference"] >= 1 and an["phases"]["attack"] >= 1
    assert an["requests"]["count"] >= 5  # the attack steps


async def test_partial_run_shapes_without_crashing(tmp_path):
    """An in-progress run (recon only, no Conference/attacks) must shape cleanly to empty states."""
    run_id = await build_minimal(tmp_path)
    with ReviewData(tmp_path) as rd:
        run, events, reports = rd.run(run_id), rd.events(run_id), rd.reports(run_id)
    assert views.replay(events, reports)["phases"] == ["recon"]
    assert views.findings_board(reports)["clusters"] == []       # no conference ran
    assert views.transcript(reports)["rounds"] == []
    assert views.attacks_log(reports)["attacks"] == []
    ov = views.run_overview(run, events, reports)
    assert ov["counts"]["findings"] == 1 and ov["counts"]["attacks"] == 0
    assert ov["verdicts"] == {"confirmed": 0, "refuted": 0, "inconclusive": 0}
    views.analysis(events, reports)  # must not raise on a near-empty timeline


async def test_tui_renders_a_run_without_error(tmp_path):
    """The TUI stub reuses the view layer and renders a completed run to ASCII-safe markup."""
    from bugginbaby.review import tui
    run_id = await build_fixture(tmp_path)
    with ReviewData(tmp_path) as rd:
        out = tui.render_run(rd, run_id)
    assert "security_misconfiguration" in out and "confirmed" in out and "refuted" in out
    assert out.isascii()  # terminal-safe (no chars that break a cp1252 console)
    assert tui.main([str(tmp_path)]) == 0 and tui.main([str(tmp_path), run_id]) == 0


async def test_split_reports_classifies_each_kind(built):
    """split_reports is the classifier everything downstream depends on: findings (carry vuln_class),
    the one conference report (transcript/ranked), and attack reports (agent 'attack.*')."""
    data_dir, run_id = built
    _rd, run, events, reports = _read(data_dir, run_id)
    findings, conference, attacks = views.split_reports(reports)
    assert len(findings) == 3 and all(f.get("vuln_class") for f in findings)
    assert conference is not None and "ranked" in conference and "transcript" in conference
    assert len(attacks) == 2 and all(a["agent"].startswith("attack.") for a in attacks)


async def test_phase_map_covers_emitted_kinds(built):
    """Every event kind the pipeline emits is either mapped in _PHASE or is known telemetry — so a
    new event kind can't silently fall through the replay's phase assignment unnoticed."""
    data_dir, run_id = built
    _rd, run, events, reports = _read(data_dir, run_id)
    kinds = {e["kind"] for e in events}
    uncovered = kinds - set(views._PHASE) - views._TELEMETRY
    assert uncovered == set(), f"emitted event kinds with no _PHASE entry: {sorted(uncovered)}"


async def test_overview_counts_match_reports(built):
    """run_overview's counts are recomputable from the reports/events — guards the shaping arithmetic
    beyond the fixture's absolute magic numbers."""
    data_dir, run_id = built
    _rd, run, events, reports = _read(data_dir, run_id)
    findings, conference, attacks = views.split_reports(reports)
    ov = views.run_overview(run, events, reports)
    assert ov["counts"]["findings"] == len(findings)
    assert ov["counts"]["attacks"] == len(attacks)
    assert ov["counts"]["clusters"] == len((conference or {}).get("ranked", []))
    assert ov["counts"]["plans"] == len((conference or {}).get("plans", []))
    assert ov["events"] == len(events)


def test_path_reduces_target_urls_to_their_path():
    """views._path renders request URLs as target-space paths in the replay/attacks views.
    It must drop scheme+host, keep the path+query, and never raise on odd inputs."""
    assert views._path("http://172.30.0.10:3000/ftp/acquisitions.md") == "/ftp/acquisitions.md"
    assert views._path("http://172.30.0.10:3000/api/baskets?id=1") == "/api/baskets?id=1"
    assert views._path("http://172.30.0.10:3000/") == "/"
    assert views._path("http://172.30.0.10:3000") == "/"   # no path -> root, not an IndexError
    assert views._path("/already/a/path") == "/already/a/path"  # schemeless passes through
    assert views._path("") == ""


def test_span_ms_handles_sparse_and_malformed_timestamps():
    """analysis()'s duration helper must degrade to None (never raise) when it can't measure a
    span, and compute milliseconds when it can."""
    assert views._span_ms([]) is None                                      # no events
    assert views._span_ms([{"ts": "2026-11-12T22:00:00+00:00"}]) is None   # need two points
    assert views._span_ms([{"kind": "x"}, {"kind": "y"}]) is None          # no ts field
    assert views._span_ms([{"ts": "nope"}, {"ts": "also-nope"}]) is None   # unparseable -> None
    assert views._span_ms([{"ts": "2026-11-12T22:00:00+00:00"},
                           {"ts": "2026-11-12T22:00:01+00:00"}]) == 1000.0


def test_span_ms_tolerates_non_string_timestamps():
    """L7: a non-string truthy ts (e.g. an int epoch) must degrade to None, not raise TypeError
    (which would 500 /api/run/{id})."""
    assert views._span_ms([{"ts": 1699999999}, {"ts": 1700000001}]) is None
