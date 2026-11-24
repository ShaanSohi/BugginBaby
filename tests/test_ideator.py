import inspect

import frontmatter
import httpx
import pytest

from bugginbaby import __main__ as cli
from bugginbaby import ideator
from bugginbaby.ideator import Hypothesis, build_ideator, ideate, load_matrix, run_ideator
from bugginbaby.labclient import LabClient, Refused
from bugginbaby.llm import CallStats, LLMError
from bugginbaby.store import Store
from tests.fakes import FakeGovern, Recorder, refuse
from tests.fakes import routes as gateway_routes
from tests.test_recon import TARGET, site

pytestmark = pytest.mark.anyio

CANNED = Hypothesis(
    observed_evidence=["main.js references /api/Users", "GET /api/Users returned 401 with an Express error page"],
    reasoning="The bundle exposes /api/Users and the 401 error page fingerprints Express; an insider with a "
              "valid token may be able to enumerate other users by id if authorization is only checked for presence.",
    hypothesis="GET /api/Users/{id} returns other users' records to any authenticated user (IDOR).",
    affected_endpoints=["/api/Users/{id}"],
    suggested_test="Register user A, obtain a token, request /api/Users/<id of B>, compare with A's id.",
    confidence=0.55,
)


def _hyp(confidence):
    return Hypothesis(
        observed_evidence=["GET /api/Users returned 401 with an Express error page"],
        reasoning="r" * 80,
        hypothesis="GET /api/Users/{id} returns other users' records to any authenticated user (IDOR).",
        affected_endpoints=["/api/Users/{id}"],
        suggested_test="Request another user's id and compare the record.",
        confidence=confidence,
    )


def test_ideator_confidence_out_of_range_is_kept_and_clamped():
    """The 3B coder sometimes emits confidence > 1 (a percentage). `confidence` is DISPLAY-ONLY — it is
    never aggregated into judgment (containment invariant) — so a finding must be KEPT with the value
    sanitized into [0,1], never dropped whole over an unused display field."""
    assert _hyp(1.5).confidence == 1.0
    assert _hyp(-0.2).confidence == 0.0


def test_ideator_confidence_in_range_unchanged():
    assert _hyp(0.55).confidence == 0.55


def test_ideator_over_long_evidence_is_capped_not_dropped():
    """json-mode removed the grammar's implicit cap, so a 3B over-enumerates observed_evidence (42 items).
    Keep the finding, truncate the evidence to the cap — not reject the whole finding (was max_length=10)."""
    h = Hypothesis(observed_evidence=[f"ev{i}" for i in range(42)], reasoning="r" * 80,
                   hypothesis="h" * 20, affected_endpoints=["/x"],
                   suggested_test="do the test now", confidence=0.5)
    assert len(h.observed_evidence) == 10 and h.observed_evidence[0] == "ev0"


def fake_llm(calls=None, fail=False):
    def llm(role, system, user, schema):
        if calls is not None:
            calls.append((role, system, user, schema))
        if fail:
            raise LLMError("model output failed schema twice")
        return CANNED, CallStats(role, "ollama", "fake-model", 12.0, 100, 50, 1, 9.0, 3.0)
    return llm


@pytest.fixture
async def store(tmp_path):
    s = await Store.open(tmp_path)
    yield s
    await s.close()


def client_for(rec, govern=None):
    return LabClient(TARGET, govern=govern or FakeGovern(), routes=gateway_routes, transport=httpx.MockTransport(rec))


async def run(store, llm=None, routes=None, **kw):
    rec = Recorder(site(routes))
    gov = FakeGovern()
    path = await run_ideator(TARGET, "broken_access_control", "insider", store=store,
                             client_factory=lambda t: client_for(rec, gov), llm=llm or fake_llm(), govern=gov, **kw)
    return path, store, rec


async def test_ideator_end_to_end_fake(store, tmp_path):
    path, store, rec = await run(store)
    post = frontmatter.load(path)
    assert (post["vuln_class"], post["persona"], post["confidence"], post["model"]) == \
        ("broken_access_control", "insider", 0.55, "fake-model")
    assert "## Reasoning" in post.content and CANNED.reasoning in post.content
    events = await store.events(post["run_id"])
    kinds = [e["kind"] for e in events]
    assert kinds[:2] == ["run_started", "governor_decision"]
    assert kinds[-4:] == ["recon_complete", "llm_call", "report_saved", "run_finished"]
    assert kinds.count("http_request") == len(rec.requests) > 0
    assert events[-1]["payload"]["status"] == "ok"


async def test_every_logged_request_dialled_loopback_only(store, tmp_path):
    path, store, _ = await run(store)
    reqs = [e["payload"] for e in await store.events(frontmatter.load(path)["run_id"]) if e["kind"] == "http_request"]
    assert reqs and all(r["endpoint"].startswith("http://127.0.0.1:3000/") for r in reqs)
    assert not any("172.30.0.10" in r["endpoint"] for r in reqs)
    assert all(r["target_url"].startswith(TARGET) for r in reqs)


async def test_prompt_carries_class_persona_rules_and_observation(store, tmp_path):
    calls = []
    await run(store, llm=fake_llm(calls))
    role, system, user, schema = calls[0]
    m = load_matrix()
    assert role == "ideator" and schema is Hypothesis
    assert m["vuln_classes"]["broken_access_control"]["brief"] in system
    assert m["personas"]["insider"]["brief"] in system
    assert "do not send requests" in system.lower()
    assert "OWASP Juice Shop" in user and "/api/Users" in user


async def test_hypothesize_node_has_no_client(store, tmp_path):
    """Capability absence: the model-calling step holds no network client at all."""
    graph = build_ideator(client_for(Recorder(site())), store, fake_llm())
    data = graph.get_graph().nodes["hypothesize"].data
    fn = getattr(data, "afunc", None) or data.func
    captured = inspect.getclosurevars(fn)
    reachable = [*captured.nonlocals.values(), *captured.globals.values()]
    assert inspect.iscoroutinefunction(fn)
    assert not any(isinstance(v, LabClient) for v in reachable)
    assert "client" not in captured.nonlocals


async def test_llm_stats_recorded_with_queue_ms(store, tmp_path):
    path, store, _ = await run(store)
    call = next(e["payload"] for e in await store.events(frontmatter.load(path)["run_id"]) if e["kind"] == "llm_call")
    assert call["server_ms"] == 9.0 and call["queue_ms"] == 3.0


async def test_on_llm_receives_stats(store, tmp_path):
    run_id = await store.start_run(TARGET)
    seen = []
    await ideate(run_id, "injection", "insider", target_url=TARGET, store=store,
                 client=client_for(Recorder(site())), llm=fake_llm(), on_llm=seen.append)
    assert len(seen) == 1 and seen[0].queue_ms == 3.0


async def test_checkpoint_awaited_between_steps_only(store, tmp_path):
    """The pool's pause hook fires exactly at the three step boundaries — before recon (nothing
    sent yet), between recon and the model call, between the model call and the report — never
    in the middle of a step."""
    run_id = await store.start_run(TARGET)
    rec, llm_calls, marks = Recorder(site()), [], []

    async def checkpoint():
        marks.append((len(rec.requests), len(llm_calls), len(list((tmp_path / "notebook").rglob("*.md")))))

    await ideate(run_id, "injection", "insider", target_url=TARGET, store=store, client=client_for(rec),
                 llm=fake_llm(llm_calls), checkpoint=checkpoint)
    n = len(rec.requests)
    assert n > 0 and marks == [(0, 0, 0), (n, 0, 0), (n, 1, 0)]


@pytest.mark.parametrize("vuln_class, persona", [("nope", "insider"), ("injection", "nope")])
async def test_unknown_ids_rejected(store, tmp_path, vuln_class, persona):
    rec = Recorder(site())
    with pytest.raises(ValueError, match="valid"):
        await run_ideator(TARGET, vuln_class, persona, store=store, client_factory=lambda t: client_for(rec),
                          llm=fake_llm(), govern=FakeGovern())
    assert rec.requests == []


async def test_ideator_records_llm_failure(store, tmp_path):
    with pytest.raises(LLMError):
        await run(store, llm=fake_llm(fail=True))
    run_id = (await store.runs(TARGET))[0]["run_id"]
    events = await store.events(run_id)
    assert [e["kind"] for e in events][-2:] == ["llm_error", "run_finished"]
    assert events[-1]["payload"]["status"] == "llm_error" and await store.reports(run_id) == []


async def test_refused_target_sends_nothing_and_is_recorded(store, tmp_path):
    built = []
    with pytest.raises(Refused):
        await run_ideator("http://127.0.0.1:3000/", "injection", "insider", store=store,
                          client_factory=lambda t: built.append(t), llm=fake_llm(), govern=lambda t: refuse(t))
    assert built == []                                       # no client is even created
    events = await store.events((await store.runs("http://127.0.0.1:3000/"))[0]["run_id"])
    assert [e["kind"] for e in events] == ["run_started", "governor_decision", "run_finished"]
    assert events[-1]["payload"]["status"] == "refused"


async def test_bind_refusal_is_recorded_as_refused_run(store, tmp_path):
    """Gate says LAB but the client can't bind (e.g. route mismatch): still a recorded refusal."""

    def cannot_bind(target):
        raise Refused("no unique gateway route")
    with pytest.raises(Refused):
        await run_ideator(TARGET, "injection", "insider", store=store, client_factory=cannot_bind,
                          llm=fake_llm(), govern=FakeGovern())
    events = await store.events((await store.runs(TARGET))[0]["run_id"])
    assert events[-1]["kind"] == "run_finished" and events[-1]["payload"]["status"] == "refused"


async def test_network_error_logged_as_request_event_and_run_completes(store, tmp_path):
    def timeout():
        raise httpx.ReadTimeout("slow")
    path, store, rec = await run(store, routes={"/ftp": timeout})
    events = await store.events(frontmatter.load(path)["run_id"])
    reqs = [e["payload"] for e in events if e["kind"] == "http_request"]
    assert len(reqs) == len(rec.requests)                                  # log == wire, failures included
    failed = [r for r in reqs if r["error"]]
    assert len(failed) == 1 and failed[0]["status"] is None and "ReadTimeout" in failed[0]["error"]
    assert events[-1]["payload"]["status"] == "ok"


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
