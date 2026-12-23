import asyncio
import time

import httpx
import pytest
import yaml

from bugginbaby import __main__ as cli
from bugginbaby import ideator
from bugginbaby.ideator import ROSTER_YAML, load_matrix, load_roster, run_swarm
from bugginbaby.labclient import LabClient, Refused
from bugginbaby.llm import CallStats, LLMError
from bugginbaby.pool import load_pool_config
from bugginbaby.resources import ResourceSample
from bugginbaby.store import Store
from tests.fakes import FakeGovern, Recorder, refuse
from tests.fakes import routes as gateway_routes
from tests.test_ideator import CANNED
from tests.test_recon import TARGET, site

FAST = load_pool_config().model_copy(update={"tick_seconds": 0.005, "min_dwell_seconds": 0.0})
FOUR = [("broken_access_control", "insider"), ("broken_access_control", "recon_maximalist"),
        ("security_misconfiguration", "recon_maximalist"), ("sensitive_data_crypto", "insider")]


def calm():
    return ResourceSample(40.0, 50.0, 60.0)


def llm_that(fail_for=(), crash_for=(), delay=0.0):
    """Sync fake model (it runs in a worker thread, like the real one). fail_for raises LLMError;
    crash_for raises a generic exception (an unexpected crash, not a handled model failure)."""
    def llm(role, system, user, schema):
        time.sleep(delay)
        if any(f"Persona you think as: {p}" in system for p in crash_for):
            raise RuntimeError("unexpected agent crash")
        if any(f"Persona you think as: {p}" in system for p in fail_for):
            raise LLMError("model output failed schema twice")
        return CANNED, CallStats(role, "ollama", "fake-model", 12.0, 100, 50, 1, 9.0, 3.0)
    return llm


class Clients:
    """client_factory for tests: each agent gets its own bound client and its own wire recorder."""
    def __init__(self, govern=None):
        self.govern = govern or FakeGovern()
        self.recorders, self.built = [], []

    def __call__(self, target):
        rec = Recorder(site())
        self.recorders.append(rec)
        client = LabClient(target, govern=self.govern, routes=gateway_routes, transport=httpx.MockTransport(rec))
        self.built.append(target)
        return client

    def wire(self):
        return [str(q.url) for rec in self.recorders for q in rec.requests]


@pytest.fixture
async def store(tmp_path):
    s = await Store.open(tmp_path)
    yield s
    await s.close()


async def swarm(store, roster=FOUR, llm=None, clients=None, govern=None, **kw):
    clients = clients or Clients()
    summary = await run_swarm(TARGET, roster, store=store, pool_cfg=FAST, llm=llm or llm_that(),
                              govern=govern or FakeGovern(), client_factory=clients, sample=calm, **kw)
    return summary, clients


# --- roster -----------------------------------------------------------------------

def test_default_roster_covers_matrix():
    roster, matrix = load_roster(), load_matrix()
    assert len(roster) == 15 and len(set(roster)) == 15
    assert {vc for vc, _ in roster} == set(matrix["vuln_classes"])          # all 9 classes
    assert {p for _, p in roster} == set(matrix["personas"])                # all 7 personas
    per_class = {vc: [p for v, p in roster if v == vc] for vc, _ in roster}
    assert sum(1 for ps in per_class.values() if len(ps) >= 2) >= 5          # contrast groups


@pytest.mark.parametrize("roster", [
    [],
    [{"vuln_class": "injection", "persona": "insider"}, {"vuln_class": "injection", "persona": "insider"}],
    [{"vuln_class": "nope", "persona": "insider"}],
    [{"vuln_class": "injection", "persona": "nope"}],
    [{"vuln_class": "injection"}],
])
def test_roster_rejects_bad_pairs(tmp_path, roster):
    path = tmp_path / "roster.yaml"
    path.write_text(yaml.safe_dump({"roster": roster}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_roster(path)


def test_roster_file_is_the_default():
    assert ROSTER_YAML.name == "roster.yaml" and load_roster(ROSTER_YAML) == load_roster()


# --- the swarm --------------------------------------------------------------------

@pytest.mark.anyio
async def test_swarm_one_run_all_agents_reported(store):
    summary, clients = await swarm(store)
    assert summary["status"] == "ok" and summary["agents"] == {"ok": 4}
    run_id = summary["run_id"]
    assert len(await store.runs(TARGET)) == 1
    events = await store.events(run_id)
    kinds = [e["kind"] for e in events]
    assert kinds[:2] == ["run_started", "governor_decision"] and kinds[-1] == "run_finished"
    assert kinds.count("agent_started") == kinds.count("agent_finished") == 4
    assert kinds.count("report_saved") == 4 and len(await store.reports(run_id)) == 4
    assert "controller_tick" in kinds
    assert 2 <= summary["max_concurrent"] <= FAST.ceiling


@pytest.mark.anyio
async def test_swarm_every_request_on_its_gateway_and_log_is_wire(store):
    summary, clients = await swarm(store)
    events = await store.events(summary["run_id"])
    logged = [e["payload"]["endpoint"] for e in events if e["kind"] == "http_request"]
    assert logged and all(u.startswith("http://127.0.0.1:3000/") for u in logged)
    assert not any("172.30.0." in u for u in logged)
    assert sorted(logged) == sorted(clients.wire())                    # concurrent agents: log == wire
    assert summary["requests"] == len(logged)


@pytest.mark.anyio
async def test_swarm_records_partial_failure(store):
    summary, _ = await swarm(store, llm=llm_that(fail_for=["Insider"]))
    assert summary["status"] == "partial" and summary["agents"] == {"ok": 2, "llm_error": 2}
    finished = {e["agent"]: e["payload"]["status"] for e in await store.events(summary["run_id"])
                if e["kind"] == "agent_finished"}
    assert finished["broken_access_control.insider"] == "llm_error"
    # 9_025 partial-swarm telemetry: the summary names WHICH agents failed and with what status.
    assert summary["failures"].get("broken_access_control.insider") == "llm_error"
    assert len(summary["failures"]) == 2 and set(summary["failures"].values()) == {"llm_error"}


@pytest.mark.anyio
async def test_swarm_drains_when_every_agent_fails(store):
    roster = [("injection", "chaos_fuzzer"), ("injection", "naive_developer_mirror"), ("ssrf", "recon_maximalist")]
    summary, _ = await asyncio.wait_for(
        swarm(store, roster=roster, llm=llm_that(fail_for=["Chaos", "Naive", "Recon"])), timeout=30)
    assert summary["status"] == "failed" and summary["agents"] == {"llm_error": 3}
    run = (await store.runs(TARGET))[0]
    assert run["status"] == "failed" and run["finished_at"]


@pytest.mark.anyio
async def test_swarm_lab_gone_mid_run(store):
    """After a few governor calls the lab disappears: every agent ends with a recorded status,
    nothing hangs, and no request is ever sent ungoverned."""
    gov = FakeGovern(script={n: refuse for n in range(12, 10_000)})
    clients = Clients(govern=gov)
    summary, _ = await asyncio.wait_for(swarm(store, clients=clients, govern=FakeGovern()), timeout=30)
    assert summary["status"] in ("partial", "failed")
    assert sum(summary["agents"].values()) == 4
    assert len(clients.wire()) <= len(gov.calls)


@pytest.mark.anyio
async def test_swarm_cancel_records_interrupted(store):
    task = asyncio.get_running_loop().create_task(swarm(store, llm=llm_that(delay=0.5)))
    await asyncio.sleep(0.3)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    run = (await store.runs(TARGET))[0]
    assert run["status"] == "interrupted"
    last = (await store.events(run["run_id"]))[-1]
    assert last["kind"] == "run_finished" and last["payload"]["status"] == "interrupted"


@pytest.mark.anyio
async def test_swarm_refused_target_spawns_nothing(store):
    clients = Clients()
    with pytest.raises(Refused):
        await swarm(store, clients=clients, govern=lambda t: refuse(t))
    assert clients.built == []
    events = await store.events((await store.runs(TARGET))[0]["run_id"])
    assert [e["kind"] for e in events] == ["run_started", "governor_decision", "run_finished"]
    assert events[-1]["payload"]["status"] == "refused"


@pytest.mark.parametrize("status, code", [("ok", 0), ("partial", 1), ("failed", 1)])
def test_cli_swarm_exit_codes(tmp_path, monkeypatch, capsys, status, code):
    monkeypatch.setenv("BUGGINBABY_DATA", str(tmp_path))

    async def fake_swarm(*a, **k):
        return {"status": status, "run_id": "r", "agents": {}, "max_concurrent": 2, "wall_s": 1.0,
                "requests": 0, "mean_llm_s": None, "mean_queue_ratio": None, "tokens_per_s": None}
    monkeypatch.setattr(ideator, "run_swarm", fake_swarm)
    assert cli.main(["swarm", TARGET]) == code


def test_cli_swarm_refused_exits_2(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("BUGGINBABY_DATA", str(tmp_path))
    monkeypatch.setattr(ideator, "govern", lambda t: refuse(t))
    assert cli.main(["swarm", "http://127.0.0.1:3000/"]) == 2
    assert "REFUSE" in capsys.readouterr().out


@pytest.mark.anyio
async def test_swarm_records_generic_agent_crash(store):
    """Review-Focus #1 at the swarm layer: a non-LLMError crash in one agent is isolated — it is
    recorded agent_finished(status=error), the other agents finish ok, and the run is partial."""
    roster = [("injection", "chaos_fuzzer"), ("ssrf", "recon_maximalist"), ("auth_session", "social_engineer")]
    summary, _ = await swarm(store, roster=roster, llm=llm_that(crash_for=["Social-engineer-mindset"]))
    assert summary["status"] == "partial" and summary["agents"].get("error") == 1
    finished = {e["agent"]: e["payload"]["status"] for e in await store.events(summary["run_id"])
                if e["kind"] == "agent_finished"}
    assert finished["auth_session.social_engineer"] == "error"
    assert finished["injection.chaos_fuzzer"] == "ok" and finished["ssrf.recon_maximalist"] == "ok"
    kinds = [e["kind"] for e in await store.events(summary["run_id"])]
    assert kinds[-1] == "run_finished"                      # the run still drains and finishes cleanly
