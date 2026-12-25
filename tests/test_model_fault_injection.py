"""Model-path fault injection (long-run Phase 3, test 2).

Every agent reaches the model through the ONE seam `llm.complete(role, ...)`, which validates the reply
against a pydantic schema with one repair retry and a bounded timeout. These tests inject the fault classes
a real 3B model produces -- empty / truncated / malformed / wrong-schema / backend-error / slow -- and assert
the seam FAILS CLOSED (raises LLMError, never crashes or returns an unvalidated object), and that the
confirm-producing attack path turns an LLMError into INCONCLUSIVE (never a false confirm, never a crash).
"""
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest

from bugginbaby.conference import Plan
from bugginbaby.labclient import LabResponse, Refused
from bugginbaby.lab_executor import LabExecutor
from bugginbaby.llm import CallStats, LLMError, complete
from bugginbaby.store import Store
from pydantic import BaseModel


class _Schema(BaseModel):
    name: str
    count: int


def _adapter(content, *, raises=None):
    """A fake backend adapter returning fixed `content` (or raising). Signature matches llm.Adapter."""
    def adapt(spec, messages, json_schema):
        if raises is not None:
            raise raises
        return content, 1, 1, 0.0
    return adapt


@pytest.mark.parametrize("content,raises", [
    ("", None),                         # empty output
    ('{"name": "x", "coun', None),      # truncated JSON
    ("not json at all", None),          # malformed
    ('{"name": "x"}', None),            # valid JSON, WRONG schema (missing count)
    ('{"name": 123, "count": "no"}', None),  # right keys, wrong types
    (None, RuntimeError("backend down")),    # adapter raises (model missing / connection)
])
def test_complete_fails_closed_on_bad_output(content, raises):
    # not anyio -- complete is sync; the parametrized sync test runs under the module marker harmlessly
    with pytest.raises(LLMError):
        complete("attack_reviewer", "sys", "user", _Schema,
                 adapters={"ollama": _adapter(content, raises=raises)})


def test_complete_never_returns_unvalidated_object():
    # a backend that returns a DIFFERENT valid-JSON-but-wrong shape must never slip through as the schema
    with pytest.raises(LLMError):
        complete("attack_reviewer", "s", "u", _Schema,
                 adapters={"ollama": _adapter('{"unexpected": true}')})


# --- the confirm path fails closed under model faults (no false-confirm, no crash) ---

TARGET = "http://172.30.0.10:3000/"


def _resp(status=200, body="ok"):
    return LabResponse(target_url=TARGET, endpoint="http://127.0.0.1:3000/", status=status, headers={},
                       body=body, truncated=False, elapsed_ms=1.0, error=None)


class _Client:
    def __init__(self, target_url, responses):
        self.base = urlsplit(target_url); self.responses = list(responses); self.i = 0
    def _d(self, method, url):
        p = urlsplit(url)
        if (p.scheme, p.hostname, p.port) != (self.base.scheme, self.base.hostname, self.base.port):
            raise Refused(f"{url} not this client's target")
        r = self.responses[min(self.i, len(self.responses) - 1)]; self.i += 1; return r
    def get(self, url): return self._d("GET", url)
    def send(self, method, url, *, headers=None, body=None): return self._d(method, url)
    def close(self): pass


def _plan():
    return Plan(cluster_id="c1", title="t", steps=["s"], attack_pair_structure="driver+reviewer",
                preconditions=["p"], success_signal="GET /rest/admin returns another user's record")


async def _seed(store):
    run_id = await store.start_run(TARGET)
    await store.save_report(run_id, "ideator.seed",
                            {"target": TARGET, "vuln_class": "broken_access_control", "model": "ideator"})
    return run_id


@pytest.mark.anyio
async def test_attack_inconclusive_when_driver_model_unusable(tmp_path):
    store = await Store.open(tmp_path)
    try:
        run_id = await _seed(store)
        def llm(role, system, user, schema):          # the FIRST call (driver) is unusable
            raise LLMError("driver output never validated")
        res = await LabExecutor().execute(run_id, _plan(), SimpleNamespace(cluster_id="c1"), store=store,
                                          client_factory=lambda t: _Client(t, [_resp()]), llm=llm)
        assert res.outcome == "inconclusive" and res.impact_grade is None   # fail-closed, never confirmed
        assert "unusable" in res.reason                                       # the LLMError path (D2(b)) was taken
        term = [e for e in await store.events(run_id) if e["kind"] == "inconclusive"][-1]
        assert term["payload"].get("llm_error") is True                       # recorded on the terminal event
    finally:
        await store.close()


@pytest.mark.anyio
async def test_attack_inconclusive_when_reviewer_model_unusable(tmp_path):
    store = await Store.open(tmp_path)
    try:
        run_id = await _seed(store)
        def llm(role, system, user, schema):          # driver OK, reviewer unusable
            if role == "attack_pair":
                return schema(method="GET", path="/rest/admin", done=False), CallStats(
                    role, "fake", "m", 1.0, 1, 1, 1, 0.0)
            raise LLMError("reviewer output never validated")
        res = await LabExecutor().execute(run_id, _plan(), SimpleNamespace(cluster_id="c1"), store=store,
                                          client_factory=lambda t: _Client(t, [_resp()]), llm=llm)
        assert res.outcome == "inconclusive"           # a broken reviewer can NEVER yield a confirm
    finally:
        await store.close()
