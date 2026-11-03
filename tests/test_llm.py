import json

import pytest
from pydantic import BaseModel, Field

from bugginbaby.llm import LLMError, complete
from bugginbaby.models import model_for


class Out(BaseModel):
    reasoning: str = Field(min_length=5)
    confidence: float = Field(ge=0, le=1)


GOOD = json.dumps({"reasoning": "because the id is sequential", "confidence": 0.7})


class FakeAdapter:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, spec, messages, json_schema):
        self.calls.append((spec, messages, json_schema))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply, 11, 22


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
