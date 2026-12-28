"""Provider seam (DESIGN §3): agents call complete(role, ...) and never name a model or a backend.

The role's model comes from config/models.yaml. Output is a structured-output contract: the
pydantic schema is handed to the backend (Ollama's `format=`) and the reply is validated, with
one retry carrying the validation error. Adding a backend = one adapter function + ADAPTERS entry.
"""
import json
import os
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TypeVar

import ollama
from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

from bugginbaby.models import ModelSpec, model_for

T = TypeVar("T", bound=BaseModel)
# (spec, messages, json_schema) -> (content, prompt_tokens, completion_tokens, server_ms)
# server_ms: the backend's own processing time, if it reports one (Ollama: total_duration).
Adapter = Callable[[ModelSpec, list[dict], dict], tuple[str, int | None, int | None, float | None]]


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
    server_ms: float | None = None  # time the backend spent computing
    queue_ms: float | None = None   # latency_ms - server_ms: time spent waiting for the model (pool signal)


def _call_timeout(spec: ModelSpec | None = None) -> float:
    # per backend-call budget (seconds). A role may declare its own timeout_s (a 7B-on-CPU role needs
    # minutes); otherwise the OLLAMA_CALL_TIMEOUT env (default 90s). The ollama client uses it; complete()
    # bounds ANY adapter by it. Liveness/runaway guard only -- not containment, not the bar.
    if spec is not None and spec.timeout_s is not None:
        return float(spec.timeout_s)
    return float(os.environ.get("OLLAMA_CALL_TIMEOUT", "90"))


def _num_predict() -> int:
    # generation-length cap: a backstop so no single call can run away unbounded. STEP 0 (2026-11-17)
    # showed the full-schema grammar never terminates on a 3B; json-mode + this cap bound it twice.
    return int(os.environ.get("OLLAMA_NUM_PREDICT", "2048"))


def _run_bounded(fn: Callable, timeout: float):
    """Run fn() in a daemon thread; raise TimeoutError if it exceeds `timeout`, so a hanging adapter can
    never block the pipeline. The hung thread is a daemon and cannot keep the process alive."""
    box: dict = {}

    def run():
        try:
            box["v"] = fn()
        except BaseException as e:  # noqa: BLE001 - surface the real error to the caller
            box["e"] = e

    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        raise TimeoutError(f"backend call exceeded {timeout:.0f}s")
    if "e" in box:
        raise box["e"]
    return box["v"]


def ollama_adapter(spec: ModelSpec, messages: list[dict], json_schema: dict):
    load_dotenv()
    client = ollama.Client(host=os.environ.get("OLLAMA_HOST", "http://localhost:11434"),
                           timeout=_call_timeout(spec))
    keep_alive = os.environ.get("OLLAMA_KEEP_ALIVE", "10m")  # keep the model warm across a slow run's calls
    # json-mode fix (STEP 0): constrain to valid-JSON SYNTAX only (format="json"), never the full-schema
    # grammar — that grammar makes a 3B judge run away and never terminate. The schema moves from the
    # sampler to the prompt (so the model knows the fields) + Pydantic validation in complete(). num_predict
    # caps runaway length as a second backstop.
    sys_msg = (messages[0]["content"] + "\n\nReturn ONLY a single JSON object (no prose, no markdown) that "
               "matches this JSON Schema:\n" + json.dumps(json_schema))
    om = [{"role": "system", "content": sys_msg}, *messages[1:]]
    opts = {**spec.params, "num_predict": _num_predict()}

    def _unwrap(r):
        return r.message.content, r.prompt_eval_count, r.eval_count, (r.total_duration or 0) / 1e6 or None

    # Fix C (2026-12-18): a transient 5xx ResponseError (e.g. 'prediction aborted, token repeat limit
    # reached', status 500 — the 6d109e failure) is a generation-time abort; re-sampling usually escapes it.
    # Bounded retry on a 5xx (<=2, short backoff); a 4xx (model missing, bad request) raises immediately.
    for attempt in range(3):
        try:
            return _unwrap(client.chat(model=spec.model, messages=om, format="json", options=opts,
                                       keep_alive=keep_alive))
        except ollama.ResponseError as e:
            if getattr(e, "status_code", 0) >= 500 and attempt < 2:
                time.sleep(0.4 * (attempt + 1))
                continue
            raise
        except Exception as e:
            if "Timeout" not in type(e).__name__:
                raise
            # NET: if json-mode times out, one UNCONSTRAINED retry (format omitted). After the json-mode fix
            # this essentially never fires; it is the backstop so a pathological grammar can never wedge the run.
            return _unwrap(client.chat(model=spec.model, messages=om, options=opts, keep_alive=keep_alive))
    raise AssertionError("unreachable")


ADAPTERS: dict[str, Adapter] = {"ollama": ollama_adapter}


def complete(role: str, system: str, user: str, schema: type[T], *,
             adapters: Mapping[str, Adapter] | None = None) -> tuple[T, CallStats]:
    spec = model_for(role)
    adapter = (ADAPTERS if adapters is None else adapters).get(spec.backend)
    if adapter is None:
        raise LLMError(f"no adapter for backend {spec.backend!r}")
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    json_schema = schema.model_json_schema()
    start, tokens_in, tokens_out, server = time.perf_counter(), 0, 0, 0.0
    # outer bound covers the ollama adapter's up-to-two internal calls (json-mode + one unconstrained
    # retry); it also bounds ANY adapter, so a hanging backend can never wedge the pipeline.
    outer = 2.2 * _call_timeout(spec)
    for attempt in (1, 2):
        try:
            content, p, c, server_ms = _run_bounded(lambda: adapter(spec, messages, json_schema), outer)
        except TimeoutError as e:
            if attempt == 2:
                raise LLMError(f"{spec.backend}/{spec.model} call timed out ({outer:.0f}s) twice") from e
            continue  # the net: one bounded retry before giving up
        except Exception as e:  # backend down, model missing...
            raise LLMError(f"{spec.backend}/{spec.model} call failed: {type(e).__name__}: {e}") from e
        tokens_in, tokens_out = tokens_in + (p or 0), tokens_out + (c or 0)
        server = None if server is None or server_ms is None else server + server_ms
        try:
            out = schema.model_validate_json(content)
        except ValidationError as e:
            if attempt == 2:
                # record a truncated raw output for diagnosis (Fix B, 2026-12-18): the pydantic message
                # heavily truncates input_value; this surfaces the actual head of the model's reply.
                raise LLMError(f"{spec.model} output failed schema twice: {e} | raw={(content or '')[:200]!r}") from e
            messages = [*messages, {"role": "assistant", "content": content},
                        {"role": "user", "content": f"Your JSON did not match the schema:\n{e}\nReturn corrected JSON only."}]
            continue
        latency = (time.perf_counter() - start) * 1000
        stats = CallStats(role, spec.backend, spec.model, latency, tokens_in or None, tokens_out or None, attempt,
                          server, None if server is None else max(0.0, latency - server))
        return out, stats
    raise AssertionError("unreachable")


def ping(timeout: float = 15.0) -> bool:
    """Is the local model backend responsive? A minimal 1-token chat on the clusterer's model, bounded by
    `timeout`; True iff it returns in time, False on any timeout/error. Used by the #13 confer watchdog
    (runner-side) to tell a slow-but-working confer from a WEDGED backend (the wedge that cost hours
    mid-marathon). Adds no import -- `ollama` is already this file's allowlisted backend; never raises."""
    try:
        spec = model_for("clusterer")
        client = ollama.Client(host=os.environ.get("OLLAMA_HOST", "http://localhost:11434"), timeout=timeout)
        _run_bounded(lambda: client.chat(model=spec.model, messages=[{"role": "user", "content": "ok"}],
                                         options={"num_predict": 1}), timeout + 2.0)
        return True
    except Exception:
        return False
