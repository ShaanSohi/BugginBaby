"""M5 Task 6 — the attack pair's verdict + evidence + telemetry recorded to the store.

Unit-level ONLY: a scripted `Fake` llm (never the real model), a `RecordingClient` stand-in for the
bound LabClient (never a socket), and a REAL tmp_path `Store` so the report round-trips through the
same SQLite + Markdown path the M4 Conference uses. No Ollama, no Docker, no live gate — that is
Task 8. These tests assert the run is persisted, human-verifiable and replayable: the attack report
is read back, every real step and the terminal verdict are logged as events, the stored evidence is
TARGET-space (never the loopback gateway), telemetry is aggregated, and a reviewer "confirmed" that a
mechanical code-check contradicts is recorded as "inconclusive" (verdict.adjudicate wired in).
"""
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest

from bugginbaby.conference import Plan
from bugginbaby.labclient import LabResponse, Refused
from bugginbaby.lab_executor import LabExecutor
from bugginbaby.llm import CallStats
from bugginbaby.store import Store

pytestmark = pytest.mark.anyio

TARGET = "http://172.30.0.10:3000/"
ENDPOINT = "http://127.0.0.1:3000/"


# --- test doubles (same shape as test_lab_executor) ------------------------------

def resp(status=200, body="ok", *, error=None):
    return LabResponse(target_url=TARGET, endpoint=ENDPOINT, status=status, headers={},
                       body=body, truncated=False, elapsed_ms=2.5, error=error)


class RecordingClient:
    """Bound to one target: records real sends, REFUSES any request not for the bound target."""
    def __init__(self, target_url, responses):
        self.base = urlsplit(target_url)
        self.responses = list(responses)
        self.sent = []
        self.i = 0

    def _dispatch(self, method, url):
        p = urlsplit(url)
        if (p.scheme, p.hostname, p.port) != (self.base.scheme, self.base.hostname, self.base.port):
            raise Refused(f"{url} is not this client's target ({self.base.netloc})")
        self.sent.append((method, url))
        r = self.responses[min(self.i, len(self.responses) - 1)]
        self.i += 1
        return r

    def get(self, url):
        return self._dispatch("GET", url)

    def send(self, method, url, *, headers=None, body=None):
        return self._dispatch(method, url)

    def close(self):
        pass


def make_factory(responses):
    created = []

    def factory(target_url):
        c = RecordingClient(target_url, responses)
        created.append(c)
        return c

    return factory, created


class Fake:
    """Scripted structured-output model keyed by role; a list is consumed one-per-call (last repeats)."""
    def __init__(self, **by_role):
        self.by_role = {k: (v if isinstance(v, list) else [v]) for k, v in by_role.items()}
        self.i = {k: 0 for k in by_role}

    def __call__(self, role, system, user, schema):
        seq = self.by_role[role]
        data = seq[min(self.i[role], len(seq) - 1)]
        self.i[role] += 1
        return schema(**data), CallStats(role, "fake", "m", 3.0, 1, 1, 1, 1.0, 0.0)


def drive(method="GET", path="/rest/admin", *, body="", headers=None, done=False, rationale="r"):
    return {"method": method, "path": path, "headers": headers or {}, "body": body,
            "rationale": rationale, "done": done}


def review(decision, *, impact_grade=None, basis=("the body exposes other users' data",), rationale="r"):
    return {"decision": decision, "impact_grade": impact_grade, "basis": list(basis), "rationale": rationale}


def a_plan(success_signal="GET /rest/admin returns another user's private record"):
    # 8_001: the default signal NAMES its surface (/rest/admin, the default drive path), as real planner
    # signals do — so an uncorroborated confirm grounds under the surface-scoped gate.
    return Plan(cluster_id="c1", title="IDOR on /rest/admin", steps=["login", "tamper id", "confirm"],
                attack_pair_structure="driver+reviewer", preconditions=["a session"],
                success_signal=success_signal)


def run_item():
    return SimpleNamespace(cluster_id="c1")


async def seed_and_run(store, llm, responses, *, plan=None, max_requests=40):
    """Seed the store the way a finished Conference would (a finding carries the target), then run."""
    run_id = await store.start_run(TARGET)
    await store.save_report(run_id, "ideator.seed",
                            {"target": TARGET, "vuln_class": "broken_access_control",
                             "persona": "insider", "model": "ideator"})
    factory, created = make_factory(responses)
    result = await LabExecutor().execute(run_id, plan or a_plan(), run_item(), store=store,
                                         client_factory=factory, llm=llm, max_requests=max_requests)
    return run_id, result, created[0] if created else None


def attack_reports(reports):
    return [r for r in reports if r.get("model") == "attack"]


# --- the five behaviors ----------------------------------------------------------

async def test_execution_report_persisted_and_readback(tmp_path):
    store = await Store.open(tmp_path)
    try:
        llm = Fake(attack_pair=[drive(path="/rest/admin")],
                   attack_reviewer=[review("confirmed", impact_grade="high", basis=["admin SECRET emails"])])
        run_id, result, _ = await seed_and_run(store, llm, [resp(200, "admin: SECRET, user emails")])
        assert result.outcome == "confirmed"

        reports = attack_reports(await store.reports(run_id))
        assert len(reports) == 1
        rpt = reports[0]
        assert rpt["outcome"] == "confirmed"
        assert rpt["impact_grade"] == "high"
        assert rpt["evidence"] and isinstance(rpt["evidence"], list)
        assert rpt["target"] == TARGET
    finally:
        await store.close()


async def test_events_record_each_step_and_verdict(tmp_path):
    store = await Store.open(tmp_path)
    try:
        # one 'continue' then 'confirmed' -> exactly two real requests (two step_executed events).
        llm = Fake(attack_pair=[drive(path="/a"), drive(path="/rest/admin")],
                   attack_reviewer=[review("continue"), review("confirmed", impact_grade="high")])
        run_id, result, _ = await seed_and_run(store, llm, [resp(200, "nothing yet"), resp(200, "admin data")])
        assert result.outcome == "confirmed" and result.requests == 2

        kinds = [e["kind"] for e in await store.events(run_id)]
        assert kinds.count("attack_started") == 1
        assert kinds.count("step_executed") == 2
        assert "confirmed" in kinds                         # the one terminal verdict
        assert kinds.index("attack_started") < kinds.index("confirmed")
    finally:
        await store.close()


async def test_evidence_is_target_space(tmp_path):
    store = await Store.open(tmp_path)
    try:
        llm = Fake(attack_pair=[drive(path="/rest/admin")],
                   attack_reviewer=[review("confirmed", impact_grade="high")])
        run_id, result, _ = await seed_and_run(store, llm, [resp(200, "admin data")])

        rpt = attack_reports(await store.reports(run_id))[0]
        urls = [s.get("url", "") for s in rpt["evidence"]]
        assert any("172.30.0.10" in u for u in urls)        # the target host
        assert all("127.0.0.1" not in u for u in urls)      # never the loopback gateway endpoint
    finally:
        await store.close()


async def test_telemetry_captured(tmp_path):
    store = await Store.open(tmp_path)
    try:
        llm = Fake(attack_pair=[drive(path="/rest/admin")],
                   attack_reviewer=[review("confirmed", impact_grade="high")])
        run_id, result, _ = await seed_and_run(store, llm, [resp(200, "admin data")])

        tel = result.telemetry
        assert tel["requests"] == 1
        assert tel["total_ms"] >= 0
        assert "time_to_verdict_ms" in tel and "model_ms" in tel
        # round-trips into the stored report too
        assert attack_reports(await store.reports(run_id))[0]["telemetry"]["requests"] == 1
    finally:
        await store.close()


async def test_contradicted_confirmed_is_recorded_inconclusive(tmp_path):
    store = await Store.open(tmp_path)
    try:
        # success_signal names a checkable 401 -> 200 transition; across TWO captured responses the status
        # stays 200 (the transition is never observed), so the code-check CONTRADICTS the reviewer's
        # "confirmed" -> inconclusive. (A single response is too short to contradict — M4.)
        plan = a_plan(success_signal="auth bypass: status 401 -> 200")
        llm = Fake(attack_pair=[drive(path="/a"), drive(path="/rest/admin")],
                   attack_reviewer=[review("continue"), review("confirmed", impact_grade="critical")])
        run_id, result, _ = await seed_and_run(store, llm, [resp(200, "ok"), resp(200, "still ok")], plan=plan)

        assert result.outcome == "inconclusive"
        assert result.impact_grade is None
        rpt = attack_reports(await store.reports(run_id))[0]
        assert rpt["outcome"] == "inconclusive"
        assert "inconclusive" in [e["kind"] for e in await store.events(run_id)]
    finally:
        await store.close()


# --- 9_005: named-vs-grounded surface emit at the confirm gate (EMIT-ONLY) --------
# The gate EMITS (never decides on) the surfaces the signal NAMED, the surfaces whose bodies actually
# GROUNDED, and the reason each confirm attempt was downgraded. Emit-only: the bar primitives and every
# `decision = ...` line stay byte-identical (scoped barcheck). Powers app 9_019 (collision view) / 9_020.

def _terminal(events):
    """The one terminal verdict event (its kind is the outcome)."""
    return [e for e in events if e["kind"] in ("confirmed", "refuted", "inconclusive")][-1]


async def test_confirm_event_emits_named_and_grounded_surfaces(tmp_path):
    store = await Store.open(tmp_path)
    try:
        # a clean confirm on the NAMED surface /rest/admin (the basis cites real body tokens)
        llm = Fake(attack_pair=[drive(path="/rest/admin")],
                   attack_reviewer=[review("confirmed", impact_grade="high", basis=["admin SECRET emails"])])
        run_id, result, _ = await seed_and_run(store, llm, [resp(200, "admin: SECRET, user emails")])
        assert result.outcome == "confirmed"

        ev = _terminal(await store.events(run_id))
        assert ev["kind"] == "confirmed"
        assert ev["payload"]["named_surfaces"] == ["/rest/admin"]
        assert "/rest/admin" in ev["payload"]["grounded_surfaces"]
        assert ev["payload"]["downgrade_reasons"] == []        # nothing was downgraded
    finally:
        await store.close()


async def test_ungrounded_confirm_downgrade_reason_is_emitted(tmp_path):
    store = await Store.open(tmp_path)
    try:
        # reviewer 'confirmed' but its basis cites NOTHING in the captured body -> the existing
        # ungrounded-scoped downgrade fires; the run exhausts to the cap -> inconclusive.
        llm = Fake(attack_pair=[drive(path="/rest/admin")],
                   attack_reviewer=[review("confirmed", impact_grade="high", basis=["unrelated zzz token"])])
        run_id, result, _ = await seed_and_run(store, llm, [resp(200, "nothing to see")], max_requests=3)
        assert result.outcome == "inconclusive"

        ev = _terminal(await store.events(run_id))
        assert "ungrounded-scoped" in ev["payload"]["downgrade_reasons"]
        assert ev["payload"]["named_surfaces"] == ["/rest/admin"]
    finally:
        await store.close()


async def test_errored_confirm_downgrade_reason_is_emitted(tmp_path):
    store = await Store.open(tmp_path)
    try:
        # reviewer 'confirmed' on an ERRORED response (no body to stand on) -> error-no-body downgrade.
        llm = Fake(attack_pair=[drive(path="/rest/admin")],
                   attack_reviewer=[review("confirmed", impact_grade="high")])
        run_id, result, _ = await seed_and_run(
            store, llm, [resp(502, "", error="upstream timeout")], max_requests=3)
        assert result.outcome == "inconclusive"

        ev = _terminal(await store.events(run_id))
        assert "error-no-body" in ev["payload"]["downgrade_reasons"]
    finally:
        await store.close()


async def test_intended_public_confirm_is_downgraded_by_fix_a(tmp_path):
    store = await Store.open(tmp_path)
    try:
        # #7 fix A: an UNCORROBORATED confirm whose claim names ONLY an intended-public endpoint
        # (/api/challenges) -- grounded in the body, so it SURVIVES the (unchanged) confirm bar -- is
        # downgraded to inconclusive by the intended-public allowlist, carrying precision_downgrade.
        llm = Fake(attack_pair=[drive(path="/api/Challenges")],
                   attack_reviewer=[review("confirmed", impact_grade="high", basis=["status success data"])])
        run_id, result, _ = await seed_and_run(
            store, llm, [resp(200, "status success data id 1 key password")],
            plan=a_plan("GET /api/Challenges -> 200 application/json :: status success data"),
            max_requests=3)
        assert result.outcome == "inconclusive"

        ev = _terminal(await store.events(run_id))
        assert ev["kind"] == "inconclusive"
        assert ev["payload"]["precision_downgrade"] == ["intended-public"]
    finally:
        await store.close()


async def test_real_exposure_confirm_is_not_downgraded_by_fix_a(tmp_path):
    store = await Store.open(tmp_path)
    try:
        # control: a confirm naming a NON-intended-public surface (/rest/admin) stands -- fix A no-op.
        llm = Fake(attack_pair=[drive(path="/rest/admin")],
                   attack_reviewer=[review("confirmed", impact_grade="high", basis=["admin SECRET emails"])])
        run_id, result, _ = await seed_and_run(store, llm, [resp(200, "admin: SECRET, user emails")])
        assert result.outcome == "confirmed"

        ev = _terminal(await store.events(run_id))
        assert "precision_downgrade" not in ev["payload"]   # the field only appears on a fix-A downgrade
    finally:
        await store.close()
