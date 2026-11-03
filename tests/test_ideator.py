import inspect

import frontmatter
import httpx
import pytest

from bugginbaby import __main__ as cli
from bugginbaby import ideator
from bugginbaby.ideator import Hypothesis, build_ideator, load_matrix, run_ideator
from bugginbaby.labclient import LabClient, Refused
from bugginbaby.llm import CallStats, LLMError
from bugginbaby.store import Store
from tests.fakes import FakeGovern, Recorder, refuse
from tests.fakes import routes as gateway_routes
from tests.test_recon import TARGET, site

CANNED = Hypothesis(
    observed_evidence=["main.js references /api/Users", "GET /api/Users returned 401 with an Express error page"],
    reasoning="The bundle exposes /api/Users and the 401 error page fingerprints Express; an insider with a "
              "valid token may be able to enumerate other users by id if authorization is only checked for presence.",
    hypothesis="GET /api/Users/{id} returns other users' records to any authenticated user (IDOR).",
    affected_endpoints=["/api/Users/{id}"],
    suggested_test="Register user A, obtain a token, request /api/Users/<id of B>, compare with A's id.",
    confidence=0.55,
)


def fake_llm(calls=None, fail=False):
    def llm(role, system, user, schema):
        if calls is not None:
            calls.append((role, system, user, schema))
        if fail:
            raise LLMError("model output failed schema twice")
        return CANNED, CallStats(role, "ollama", "fake-model", 12.0, 100, 50, 1)
    return llm


def setup(tmp_path, govern=None):
    gov = govern or FakeGovern()
    rec = Recorder(site())
    client = LabClient(TARGET, govern=gov, routes=gateway_routes, transport=httpx.MockTransport(rec))
    return Store(tmp_path), client, rec, gov


def run(tmp_path, llm=None, **kw):
    store, client, rec, gov = setup(tmp_path)
    path = run_ideator(TARGET, "broken_access_control", "insider", store=store, client=client,
                       llm=llm or fake_llm(), govern=gov, **kw)
    return path, store, rec


def test_ideator_end_to_end_fake(tmp_path):
    path, store, rec = run(tmp_path)
    post = frontmatter.load(path)
    assert (post["vuln_class"], post["persona"], post["confidence"], post["model"]) == \
        ("broken_access_control", "insider", 0.55, "fake-model")
    assert "## Reasoning" in post.content and CANNED.reasoning in post.content
    run_id = post["run_id"]
    kinds = [e["kind"] for e in store.events(run_id)]
    assert kinds[:2] == ["run_started", "governor_decision"]
    assert kinds[-4:] == ["recon_complete", "llm_call", "report_saved", "run_finished"]
    assert kinds.count("http_request") == len(rec.requests) > 0
    assert store.events(run_id)[-1]["payload"]["status"] == "ok"


def test_every_logged_request_dialled_loopback_only(tmp_path):
    path, store, _ = run(tmp_path)
    reqs = [e["payload"] for e in store.events(frontmatter.load(path)["run_id"]) if e["kind"] == "http_request"]
    assert reqs and all(r["endpoint"].startswith("http://127.0.0.1:3000/") for r in reqs)
    assert not any("172.30.0.10" in r["endpoint"] for r in reqs)
    assert all(r["target_url"].startswith(TARGET) for r in reqs)


def test_prompt_carries_class_persona_rules_and_observation(tmp_path):
    calls = []
    run(tmp_path, llm=fake_llm(calls))
    role, system, user, schema = calls[0]
    m = load_matrix()
    assert role == "ideator" and schema is Hypothesis
    assert m["vuln_classes"]["broken_access_control"]["brief"] in system
    assert m["personas"]["insider"]["brief"] in system
    assert "do not send requests" in system.lower()
    assert "OWASP Juice Shop" in user and "/api/Users" in user


def test_hypothesize_node_has_no_client(tmp_path):
    """Capability absence: the model-calling step holds no network client at all."""
    store, client, _, _ = setup(tmp_path)
    graph = build_ideator(client, store, fake_llm())
    fn = graph.get_graph().nodes["hypothesize"].data.func
    captured = inspect.getclosurevars(fn)
    reachable = [*captured.nonlocals.values(), *captured.globals.values()]
    assert not any(isinstance(v, LabClient) for v in reachable)
    assert "client" not in captured.nonlocals


@pytest.mark.parametrize("vuln_class, persona", [("nope", "insider"), ("injection", "nope")])
def test_unknown_ids_rejected(tmp_path, vuln_class, persona):
    store, client, rec, gov = setup(tmp_path)
    with pytest.raises(ValueError, match="valid"):
        run_ideator(TARGET, vuln_class, persona, store=store, client=client, llm=fake_llm(), govern=gov)
    assert rec.requests == []


def test_ideator_records_llm_failure(tmp_path):
    store, client, _, gov = setup(tmp_path)
    with pytest.raises(LLMError):
        run_ideator(TARGET, "injection", "chaos_fuzzer", store=store, client=client,
                    llm=fake_llm(fail=True), govern=gov)
    run_id = store.runs(TARGET)[0]["run_id"]
    events = store.events(run_id)
    assert [e["kind"] for e in events][-2:] == ["llm_error", "run_finished"]
    assert events[-1]["payload"]["status"] == "llm_error" and store.reports(run_id) == []


def test_refused_target_sends_nothing_and_is_recorded(tmp_path):
    store, client, rec, _ = setup(tmp_path)
    with pytest.raises(Refused):
        run_ideator("http://127.0.0.1:3000/", "injection", "insider", store=store, client=client,
                    llm=fake_llm(), govern=lambda t: refuse(t))
    assert rec.requests == []
    events = store.events(store.runs("http://127.0.0.1:3000/")[0]["run_id"])
    assert [e["kind"] for e in events] == ["run_started", "governor_decision", "run_finished"]
    assert events[-1]["payload"]["status"] == "refused"


def test_cli_ideate_refused_target_exits_2(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("BUGGINBABY_DATA", str(tmp_path))
    monkeypatch.setattr(ideator, "govern", lambda t: refuse(t))
    code = cli.main(["ideate", "http://127.0.0.1:3000/", "--vuln-class", "injection", "--persona", "insider"])
    assert code == 2 and "REFUSE" in capsys.readouterr().out


@pytest.mark.parametrize("n", ["0", "26", "abc"])
def test_cli_max_requests_capped_at_25(tmp_path, monkeypatch, n):
    monkeypatch.setenv("BUGGINBABY_DATA", str(tmp_path))
    with pytest.raises(SystemExit) as e:
        cli.main(["ideate", TARGET, "--vuln-class", "injection", "--persona", "insider", "--max-requests", n])
    assert e.value.code != 0


def test_network_error_logged_as_request_event_and_run_completes(tmp_path):
    def timeout():
        raise httpx.ReadTimeout("slow")
    store = Store(tmp_path)
    rec = Recorder(site({"/ftp": timeout}))
    client = LabClient(TARGET, govern=FakeGovern(), routes=gateway_routes, transport=httpx.MockTransport(rec))
    path = run_ideator(TARGET, "injection", "insider", store=store, client=client, llm=fake_llm(), govern=FakeGovern())
    events = store.events(frontmatter.load(path)["run_id"])
    reqs = [e["payload"] for e in events if e["kind"] == "http_request"]
    assert len(reqs) == len(rec.requests)                                  # log == wire, failures included
    failed = [r for r in reqs if r["error"]]
    assert len(failed) == 1 and failed[0]["status"] is None and "ReadTimeout" in failed[0]["error"]
    assert events[-1]["payload"]["status"] == "ok"
