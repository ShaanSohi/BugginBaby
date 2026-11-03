import frontmatter
import pytest

from bugginbaby.store import Store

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


def test_event_stream_append_only_and_ordered(tmp_path):
    s = Store(tmp_path)
    run = s.start_run("http://172.30.0.10:3000/")
    s.event(run, "a", "agent1", x=1)
    s.event(run, "b", "agent1", nested={"y": [1, 2]})
    events = s.events(run)
    assert [e["kind"] for e in events] == ["a", "b"]
    assert events[1]["payload"] == {"nested": {"y": [1, 2]}}
    assert events[0]["id"] < events[1]["id"] and events[0]["ts"] <= events[1]["ts"]
    assert all(e["agent"] == "agent1" and e["run_id"] == run for e in events)


def test_events_isolated_per_run(tmp_path):
    s = Store(tmp_path)
    r1, r2 = s.start_run("t"), s.start_run("t")
    s.event(r1, "only-r1", "a")
    assert s.events(r2) == []


def test_report_markdown_roundtrip(tmp_path):
    s = Store(tmp_path)
    run = s.start_run(REPORT["target"])
    path = s.save_report(run, "broken_access_control.insider", REPORT)
    assert path.is_relative_to(tmp_path / "notebook")
    post = frontmatter.load(path)
    for key in ("vuln_class", "persona", "confidence", "model", "target"):
        assert post[key] == REPORT[key]
    assert post["run_id"] == run and post["agent"] == "broken_access_control.insider"
    assert post["report_id"] and post["created_at"]
    for header in SECTIONS:
        assert header in post.content
    assert "- main.js references /api/Users/" in post.content
    assert s.reports(run)[0]["hypothesis"] == REPORT["hypothesis"]


def test_runs_cumulative_per_target(tmp_path):
    s = Store(tmp_path)
    a, b = s.start_run("t1"), s.start_run("t1")
    s.start_run("t2")
    s.finish_run(a, "ok")
    assert {r["run_id"] for r in s.runs("t1")} == {a, b}
    assert next(r for r in s.runs("t1") if r["run_id"] == a)["status"] == "ok"
    assert Store(tmp_path).runs("t1")  # persisted across instances


@pytest.mark.parametrize("agent", ["../evil", "a/b", "a\b", "", "x y"])
def test_report_agent_name_cannot_escape_notebook(tmp_path, agent):
    s = Store(tmp_path)
    with pytest.raises(ValueError):
        s.save_report(s.start_run("t"), agent, REPORT)
