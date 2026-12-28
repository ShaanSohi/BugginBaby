import json
import time

import pytest
from pydantic import BaseModel, Field

from bugginbaby.llm import LLMError, complete
from bugginbaby.models import model_for


class Out(BaseModel):
    reasoning: str = Field(min_length=5)
    confidence: float = Field(ge=0, le=1)


GOOD = json.dumps({"reasoning": "because the id is sequential", "confidence": 0.7})


class FakeAdapter:
    def __init__(self, *replies, server_ms=5.0, sleep_s=0.0):
        self.replies = list(replies)
        self.calls = []
        self.server_ms, self.sleep_s = server_ms, sleep_s

    def __call__(self, spec, messages, json_schema):
        self.calls.append((spec, messages, json_schema))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        time.sleep(self.sleep_s)
        return reply, 11, 22, self.server_ms


def test_returns_validated_model_and_stats():
    fake = FakeAdapter(GOOD)
    out, stats = complete("ideator", "sys", "user", Out, adapters={"ollama": fake})
    assert out == Out(reasoning="because the id is sequential", confidence=0.7)
    spec, messages, schema = fake.calls[0]
    assert spec == model_for("ideator")              # model comes from config, not a literal
    assert messages == [{"role": "system", "content": "sys"}, {"role": "user", "content": "user"}]
    assert schema == Out.model_json_schema()          # structured-output contract enforced by provider
    assert (stats.role, stats.model, stats.attempts) == ("ideator", model_for("ideator").model, 1)
    assert (stats.prompt_tokens, stats.completion_tokens) == (11, 22) and stats.latency_ms >= 0


def test_retry_then_succeed():
    fake = FakeAdapter('{"reasoning": "x", "confidence": 3}', GOOD)
    out, stats = complete("ideator", "s", "u", Out, adapters={"ollama": fake})
    assert stats.attempts == 2 and out.confidence == 0.7
    retry_messages = fake.calls[1][1]
    assert retry_messages[-1]["role"] == "user" and "confidence" in retry_messages[-1]["content"]


@pytest.mark.parametrize("bad", ["not json", '{"reasoning": "x"}', '{"reasoning": "fine reasoning", "confidence": -1}'])
def test_retry_then_fail(bad):
    fake = FakeAdapter(bad, bad)
    with pytest.raises(LLMError):
        complete("ideator", "s", "u", Out, adapters={"ollama": fake})
    assert len(fake.calls) == 2


def test_adapter_exception_becomes_llmerror():
    fake = FakeAdapter(ConnectionError("ollama down"))
    with pytest.raises(LLMError, match="ollama down"):
        complete("ideator", "s", "u", Out, adapters={"ollama": fake})


def test_unknown_backend_raises():
    with pytest.raises(LLMError, match="no adapter"):
        complete("ideator", "s", "u", Out, adapters={})


def test_queue_wait_is_client_latency_minus_server_time():
    """The pool's throughput signal: time spent waiting for the model vs. time it computed."""
    fake = FakeAdapter(GOOD, server_ms=10.0, sleep_s=0.05)
    _, stats = complete("ideator", "s", "u", Out, adapters={"ollama": fake})
    assert stats.server_ms == 10.0
    assert stats.queue_ms == pytest.approx(stats.latency_ms - 10.0)
    assert stats.queue_ms >= 35


def test_queue_wait_unknown_when_server_time_unknown():
    _, stats = complete("ideator", "s", "u", Out, adapters={"ollama": FakeAdapter(GOOD, server_ms=None)})
    assert stats.server_ms is None and stats.queue_ms is None


def test_queue_wait_never_negative():
    _, stats = complete("ideator", "s", "u", Out, adapters={"ollama": FakeAdapter(GOOD, server_ms=10_000.0)})
    assert stats.queue_ms == 0.0


# --- robustness net: nothing can wedge the pipeline (2026-11-17) ------------------

from bugginbaby import llm  # noqa: E402


def test_hanging_adapter_times_out_not_blocks(monkeypatch):
    """A hanging adapter must NOT block complete() indefinitely — it is timed out (bounded) and,
    if every attempt hangs, raises LLMError rather than wedging forever."""
    monkeypatch.setenv("OLLAMA_CALL_TIMEOUT", "1")
    fake = FakeAdapter(GOOD, GOOD, sleep_s=12)       # every call sleeps far past the timeout bound
    t0 = time.perf_counter()
    with pytest.raises(LLMError):
        complete("ideator", "s", "u", Out, adapters={"ollama": fake})
    assert time.perf_counter() - t0 < 12            # returned on the timeouts, did not wait out a single sleep


def test_timeout_then_recovers_on_retry(monkeypatch):
    """A first call that hangs past the timeout is recovered by the retry (the net)."""
    monkeypatch.setenv("OLLAMA_CALL_TIMEOUT", "1")
    n = {"c": 0}

    def adapter(spec, messages, json_schema):
        n["c"] += 1
        if n["c"] == 1:
            time.sleep(12)                           # first call hangs far past the timeout -> timed out
        return GOOD, 1, 1, 5.0

    out, stats = complete("ideator", "s", "u", Out, adapters={"ollama": adapter})
    assert out.confidence == 0.7 and stats.attempts == 2


class _FakeResp:
    def __init__(self, content):
        self.message = type("M", (), {"content": content})()
        self.prompt_eval_count = 3
        self.eval_count = 7
        self.total_duration = 1_000_000


def test_ollama_adapter_uses_json_mode_schema_in_prompt_and_caps_length(monkeypatch):
    """The fix: the real adapter constrains only to valid JSON (format='json'), injects the schema into
    the prompt so the model knows the fields, and caps generation length so no call can run away."""
    seen = {}

    class FakeClient:
        def __init__(self, *a, **k):
            seen["client_kw"] = k
        def chat(self, **kw):
            seen["chat"] = kw
            return _FakeResp(GOOD)

    monkeypatch.setattr(llm.ollama, "Client", FakeClient)
    msgs = [{"role": "system", "content": "SYSTEM"}, {"role": "user", "content": "USER"}]
    content, p, c, server = llm.ollama_adapter(model_for("falsifier"), msgs, Out.model_json_schema())
    assert content == GOOD
    assert seen["chat"]["format"] == "json"                      # JSON-syntax grammar only, not the full schema
    assert "num_predict" in seen["chat"]["options"]              # generation length capped
    assert "confidence" in seen["chat"]["messages"][0]["content"]  # schema injected into the system prompt
    assert seen["chat"]["messages"][1] == {"role": "user", "content": "USER"}  # user message unchanged


def test_ollama_adapter_retries_a_5xx_generation_abort_then_succeeds(monkeypatch):
    """Fix C (2026-12-18): a transient 5xx ResponseError (e.g. 'token repeat limit reached', the 6d109e
    failure) is a generation-time abort; re-sampling usually escapes it. Bounded retry -> success returns."""
    calls = {"n": 0}

    class FakeClient:
        def __init__(self, *a, **k): pass
        def chat(self, **kw):
            calls["n"] += 1
            if calls["n"] == 1:
                raise llm.ollama.ResponseError("prediction aborted, token repeat limit reached", 500)
            return _FakeResp(GOOD)

    monkeypatch.setattr(llm.ollama, "Client", FakeClient)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
    content, *_ = llm.ollama_adapter(model_for("falsifier"), msgs, Out.model_json_schema())
    assert content == GOOD and calls["n"] == 2          # retried once, then succeeded


def test_ollama_adapter_gives_up_after_bounded_5xx_retries(monkeypatch):
    """A persistent 5xx is bounded (not infinite) and still raises -> complete() -> LLMError -> D2(b)."""
    calls = {"n": 0}

    class FakeClient:
        def __init__(self, *a, **k): pass
        def chat(self, **kw):
            calls["n"] += 1
            raise llm.ollama.ResponseError("token repeat limit reached", 500)

    monkeypatch.setattr(llm.ollama, "Client", FakeClient)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    with pytest.raises(llm.ollama.ResponseError):
        llm.ollama_adapter(model_for("falsifier"),
                           [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}],
                           Out.model_json_schema())
    assert calls["n"] == 3                               # 1 attempt + 2 bounded retries


def test_ollama_adapter_does_not_retry_a_4xx(monkeypatch):
    """A 4xx (model missing, bad request) is deterministic — raise immediately, no retry."""
    calls = {"n": 0}

    class FakeClient:
        def __init__(self, *a, **k): pass
        def chat(self, **kw):
            calls["n"] += 1
            raise llm.ollama.ResponseError("model not found", 404)

    monkeypatch.setattr(llm.ollama, "Client", FakeClient)
    with pytest.raises(llm.ollama.ResponseError):
        llm.ollama_adapter(model_for("falsifier"),
                           [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}],
                           Out.model_json_schema())
    assert calls["n"] == 1


def test_ollama_adapter_unconstrained_retry_on_timeout(monkeypatch):
    """The net inside the adapter: if the json-mode call times out, retry ONCE unconstrained (format
    omitted) so a pathological grammar can never wedge it. (After the fix this essentially never fires.)"""
    formats = []

    class ReadTimeout(Exception):
        pass

    class FakeClient:
        def __init__(self, *a, **k):
            pass
        def chat(self, **kw):
            formats.append(kw.get("format"))
            if len(formats) == 1:
                raise ReadTimeout("read timed out")
            return _FakeResp(GOOD)

    monkeypatch.setattr(llm.ollama, "Client", FakeClient)
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
    content, *_ = llm.ollama_adapter(model_for("falsifier"), msgs, Out.model_json_schema())
    assert content == GOOD
    assert formats == ["json", None]                   # json-mode first, then one unconstrained retry


# --- per-role call timeout + keep_alive (Phase B: slow 7B-CPU roles need a long budget, 3B keep 90s) ----

from bugginbaby.models import ModelSpec  # noqa: E402


def test_call_timeout_is_per_role_with_env_fallback(monkeypatch):
    """A role may declare its own timeout_s (a slow 7B-on-CPU role needs minutes); a role without one
    falls back to the OLLAMA_CALL_TIMEOUT env, and no spec at all uses the env default too."""
    monkeypatch.setenv("OLLAMA_CALL_TIMEOUT", "123")   # non-default: pins that the env is actually read
    assert llm._call_timeout(ModelSpec(backend="ollama", model="m", timeout_s=900)) == 900.0
    assert llm._call_timeout(ModelSpec(backend="ollama", model="m")) == 123.0   # no per-role -> env
    assert llm._call_timeout() == 123.0                                          # no spec -> env


def test_ollama_adapter_honors_spec_timeout_and_passes_keep_alive(monkeypatch):
    """The real adapter binds the ollama client to the SPEC's timeout (so a 7B role isn't reaped at 90s),
    threads num_gpu from params into options (deterministic placement), and passes keep_alive (model stays
    warm across a slow run's back-to-back calls)."""
    seen = {}

    class FakeClient:
        def __init__(self, *a, **k):
            seen["client_kw"] = k
        def chat(self, **kw):
            seen["chat"] = kw
            return _FakeResp(GOOD)

    monkeypatch.setattr(llm.ollama, "Client", FakeClient)
    monkeypatch.setenv("OLLAMA_KEEP_ALIVE", "7m")           # pin the exact value, independent of CI env
    spec = ModelSpec(backend="ollama", model="x", params={"temperature": 0.2, "num_gpu": 0}, timeout_s=900)
    llm.ollama_adapter(spec, [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}],
                       Out.model_json_schema())
    assert seen["client_kw"]["timeout"] == 900.0            # per-role timeout, not the 90s env default
    assert seen["chat"]["keep_alive"] == "7m"               # keep_alive threaded through from OLLAMA_KEEP_ALIVE
    assert seen["chat"]["options"]["num_gpu"] == 0          # num_gpu from params reaches ollama options
