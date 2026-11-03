"""Provider seam (DESIGN §3): agents call complete(role, ...) and never name a model or a backend.

The role's model comes from config/models.yaml. Output is a structured-output contract: the
pydantic schema is handed to the backend (Ollama's `format=`) and the reply is validated, with
one retry carrying the validation error. Adding a backend = one adapter function + ADAPTERS entry.
"""
import os
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TypeVar

import ollama
from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

from bugginbaby.models import ModelSpec, model_for

T = TypeVar("T", bound=BaseModel)
# (spec, messages, json_schema) -> (content, prompt_tokens, completion_tokens)
Adapter = Callable[[ModelSpec, list[dict], dict], tuple[str, int | None, int | None]]


class LLMError(Exception):
    pass


@dataclass(frozen=True)
class CallStats:
    role: str
    backend: str
    model: str
    latency_ms: float
    prompt_tokens: int | None
    completion_tokens: int | None
    attempts: int


def ollama_adapter(spec: ModelSpec, messages: list[dict], json_schema: dict):
    load_dotenv()
    client = ollama.Client(host=os.environ.get("OLLAMA_HOST", "http://localhost:11434"))
    r = client.chat(model=spec.model, messages=messages, format=json_schema, options=spec.params)
    return r.message.content, r.prompt_eval_count, r.eval_count


ADAPTERS: dict[str, Adapter] = {"ollama": ollama_adapter}


def complete(role: str, system: str, user: str, schema: type[T], *,
             adapters: Mapping[str, Adapter] | None = None) -> tuple[T, CallStats]:
    spec = model_for(role)
    adapter = (ADAPTERS if adapters is None else adapters).get(spec.backend)
    if adapter is None:
        raise LLMError(f"no adapter for backend {spec.backend!r}")
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    json_schema = schema.model_json_schema()
    start, tokens_in, tokens_out = time.perf_counter(), 0, 0
    for attempt in (1, 2):
        try:
            content, p, c = adapter(spec, messages, json_schema)
        except Exception as e:  # backend down, model missing, timeout...
            raise LLMError(f"{spec.backend}/{spec.model} call failed: {type(e).__name__}: {e}") from e
        tokens_in, tokens_out = tokens_in + (p or 0), tokens_out + (c or 0)
        try:
            out = schema.model_validate_json(content)
        except ValidationError as e:
            if attempt == 2:
                raise LLMError(f"{spec.model} output failed schema twice: {e}") from e
            messages = [*messages, {"role": "assistant", "content": content},
                        {"role": "user", "content": f"Your JSON did not match the schema:\n{e}\nReturn corrected JSON only."}]
            continue
        stats = CallStats(role, spec.backend, spec.model, (time.perf_counter() - start) * 1000,
                          tokens_in or None, tokens_out or None, attempt)
        return out, stats
    raise AssertionError("unreachable")
