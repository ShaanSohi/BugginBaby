"""Adaptive concurrency pool (DESIGN §5, CHAT_REFERENCE §5).

Floor/ceiling are a band, not a target: the controller moves the target inside it, one step
per tick, from two signals — resources (CPU/RAM/VRAM: a hard gate, aggressive by design) and
the model-queue ratio (time agents wait for the model / time it computes: the fine-tuning
signal underneath). Every decision states its readings and the rule that fired, because the
controller's reasoning is part of what the operator studies.

The controller never cancels or interrupts an agent. Lowering the target only stops refills;
"pause" holds agents at their next step BOUNDARY (the checkpoint they await) under extreme RAM.
Only the operator (cancelling the run) stops running agents.
"""
import asyncio
import time
from collections import deque
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from bugginbaby.llm import CallStats
from bugginbaby.resources import ResourceSample

POOL_YAML = Path(__file__).resolve().parent.parent / "config" / "pool.yaml"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Limits(_Strict):
    cpu_percent: float = Field(gt=0, le=100)
    ram_percent: float = Field(gt=0, le=100)
    vram_percent: float = Field(gt=0, le=100)


class Extreme(_Strict):
    ram_percent: float = Field(gt=0, le=100)


class Queue(_Strict):
    add_below: float = Field(ge=0)
    drop_above: float = Field(gt=0)
    window_calls: int = Field(ge=1)

    @model_validator(mode="after")
    def _ordered(self):
        if self.drop_above <= self.add_below:
            raise ValueError("queue.drop_above must be greater than queue.add_below")
        return self


class PoolConfig(_Strict):
    floor: int = Field(ge=1)
    ceiling: int = Field(ge=1, le=64)
    tick_seconds: float = Field(gt=0)
    min_dwell_seconds: float = Field(ge=0)
    limits: Limits
    extreme: Extreme
    queue: Queue

    @model_validator(mode="after")
    def _consistent(self):
        if self.floor > self.ceiling:
            raise ValueError(f"floor {self.floor} is above ceiling {self.ceiling}")
        if self.extreme.ram_percent < self.limits.ram_percent:
            raise ValueError("extreme.ram_percent must be at or above limits.ram_percent")
        return self


def load_pool_config(path: Path = POOL_YAML) -> PoolConfig:
    return PoolConfig.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))  # ValueError


class Throughput:
    """Model-queue signal over the last N model calls that reported their server time."""
    def __init__(self, window_calls: int):
        self._calls: deque[tuple[float, float, int]] = deque(maxlen=window_calls)

    def record(self, stats: CallStats) -> None:
        if stats.server_ms and stats.queue_ms is not None:
            self._calls.append((stats.queue_ms, stats.server_ms, stats.completion_tokens or 0))

    def queue_ratio(self) -> float | None:
        server = sum(s for _, s, _ in self._calls)
        return sum(q for q, _, _ in self._calls) / server if server else None

    def tokens_per_s(self) -> float | None:
        server = sum(s for _, s, _ in self._calls)
        return sum(t for _, _, t in self._calls) / (server / 1000) if server else None


@dataclass(frozen=True)
class Tick:
    action: str  # add | hold | drop | pause
    target: int
    reason: str


def _pct(v: float | None) -> str:
    return "n/a" if v is None else f"{v:.1f}%"


def decide(target: int, running: int, sample: ResourceSample, queue_ratio: float | None,
           since_change: float, cfg: PoolConfig) -> Tick:
    """Pure controller step. Rules in order; the reason names the readings and the rule."""
    readings = (f"[cpu {_pct(sample.cpu)} ram {_pct(sample.ram)} vram {_pct(sample.vram)} "
                f"queue {'no data' if queue_ratio is None else f'{queue_ratio:.2f}'}]")

    def tick(action: str, new: int, why: str) -> Tick:
        return Tick(action, min(max(new, cfg.floor), cfg.ceiling), f"{action}: {why} {readings}")

    if sample.ram is not None and sample.ram > cfg.extreme.ram_percent:
        return tick("pause", target, f"RAM is above the extreme level {cfg.extreme.ram_percent:g}% — agents hold "
                                     "at their next step boundary; none is interrupted")
    if since_change < cfg.min_dwell_seconds:
        return tick("hold", target, f"dwell: last change {since_change:.0f}s ago (< {cfg.min_dwell_seconds:g}s); "
                                    "letting the signals settle")
    for name, value, limit in (("cpu", sample.cpu, cfg.limits.cpu_percent), ("ram", sample.ram, cfg.limits.ram_percent)):
        if value is None:
            return tick("hold", target, f"{name} unreadable — an unknown reading is never treated as spare capacity")
        if value > limit:
            return tick("hold", target, f"{name} over its {limit:g}% limit — no new agents")
    if sample.vram is not None and sample.vram > cfg.limits.vram_percent:
        return tick("hold", target, f"vram over its {cfg.limits.vram_percent:g}% limit — no new agents")
    if queue_ratio is not None and queue_ratio > cfg.queue.drop_above:
        if target > cfg.floor:
            return tick("drop", target - 1, f"agents wait on the model {queue_ratio:.2f}x as long as it computes "
                                            f"(> {cfg.queue.drop_above:g}) — lowering the target; running agents "
                                            "finish, their slot is not refilled")
        return tick("hold", target, f"agents wait on the model, but already at the floor ({cfg.floor})")
    if running < target:
        return tick("hold", target, f"{target - running} slot(s) already free (running {running} < target {target})")
    if target >= cfg.ceiling:
        return tick("hold", target, f"at the ceiling ({cfg.ceiling}): hard cap, independent of resources")
    if queue_ratio is None:
        return tick("add", target + 1, "resources within limits and no model data yet — exploring one step up")
    if queue_ratio <= cfg.queue.add_below:
        return tick("add", target + 1, f"model has spare capacity (queue {queue_ratio:.2f} <= "
                                       f"{cfg.queue.add_below:g}) and resources within limits")
    return tick("hold", target, f"queue between thresholds ({cfg.queue.add_below:g}..{cfg.queue.drop_above:g})")


async def run_pool(items: Iterable[Any], worker: Callable[[Any, Callable[[], Awaitable[Any]]], Awaitable[str | None]],
                   *, cfg: PoolConfig, sample: Callable[[], ResourceSample], throughput,
                   on_event: Callable[..., Awaitable[None]], clock=time.monotonic) -> list[tuple[Any, str]]:
    """Run every item through `worker(item, checkpoint)` with adaptive concurrency.
    Returns [(item, status)]; a worker exception is recorded as status "error", never fatal."""
    pending, running, results = deque(items), {}, []
    target, last_change = cfg.floor, clock()
    gate = asyncio.Event()
    gate.set()

    async def tick() -> None:
        nonlocal target, last_change
        s = await asyncio.to_thread(sample)
        ratio = throughput.queue_ratio()
        t = decide(target, len(running), s, ratio, clock() - last_change, cfg)
        if t.action in ("add", "drop"):
            target, last_change = t.target, clock()
        (gate.clear if t.action == "pause" else gate.set)()
        await on_event("controller_tick", action=t.action, target=target, running=len(running),
                       pending=len(pending), cpu=s.cpu, ram=s.ram, vram=s.vram, queue_ratio=ratio,
                       tokens_per_s=throughput.tokens_per_s(), reason=t.reason)

    async def finish(task: asyncio.Task) -> None:
        item = running.pop(task)
        error = task.exception()
        status = "error" if error else (task.result() or "ok")
        results.append((item, status))
        await on_event("agent_finished", item=item, status=status, running=len(running),
                       error=None if error is None else f"{type(error).__name__}: {error}")

    try:
        await tick()  # first reading before anyone starts: an extreme start pauses before step 1
        next_tick = clock() + cfg.tick_seconds
        while pending or running:
            while pending and len(running) < target:
                item = pending.popleft()
                running[asyncio.create_task(worker(item, gate.wait))] = item
                await on_event("agent_started", item=item, running=len(running), target=target)
            done, _ = await asyncio.wait(running, timeout=max(0.0, next_tick - clock()),
                                         return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                await finish(task)
            if clock() >= next_tick:
                await tick()
                next_tick = clock() + cfg.tick_seconds
    except asyncio.CancelledError:  # the operator stopped the run: only then are agents stopped
        for task in running:
            task.cancel()
        await asyncio.gather(*running, return_exceptions=True)
        raise
    return results
