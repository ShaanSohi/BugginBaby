import asyncio

import pytest
import yaml

from bugginbaby.llm import CallStats
from bugginbaby.pool import POOL_YAML, PoolConfig, Throughput, decide, load_pool_config, run_pool
from bugginbaby.resources import ResourceSample

CFG = load_pool_config()
FREE = ResourceSample(cpu=40.0, ram=50.0, vram=60.0)


def fast(**overrides) -> PoolConfig:
    """The real config, with test-speed timing."""
    return CFG.model_copy(update={"tick_seconds": 0.005, "min_dwell_seconds": 0.0, **overrides})


# --- config ---------------------------------------------------------------------

def test_default_config_matches_the_approved_plan():
    assert (CFG.floor, CFG.ceiling, CFG.tick_seconds, CFG.min_dwell_seconds) == (2, 6, 3, 15)
    assert (CFG.limits.cpu_percent, CFG.limits.ram_percent, CFG.limits.vram_percent) == (100, 90, 98)
    assert CFG.extreme.ram_percent == 97
    assert (CFG.queue.add_below, CFG.queue.drop_above, CFG.queue.window_calls) == (0.25, 1.0, 6)


@pytest.mark.parametrize("change", [
    {"floor": 7},                        # floor > ceiling
    {"floor": 0},
    {"ceiling": 600},                    # typo-sized ceiling
    {"tick_seconds": 0},
    {"surprise": 1},                     # unknown key
    {"extreme": {"ram_percent": 80}},    # extreme below the normal RAM limit
    {"queue": {"add_below": 1.0, "drop_above": 0.5, "window_calls": 6}},  # drop <= add
    {"limits": {"cpu_percent": 101, "ram_percent": 90, "vram_percent": 98}},
])
def test_pool_config_rejects_bad_values(tmp_path, change):
    data = {**yaml.safe_load(POOL_YAML.read_text(encoding="utf-8")), **change}
    path = tmp_path / "pool.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ValueError):
        load_pool_config(path)


# --- the controller: one row per rule ---------------------------------------------

@pytest.mark.parametrize("target, running, sample, ratio, since, action, new_target, why", [
    (3, 3, ResourceSample(40, 98, 60), 0.0, 99, "pause", 3, "extreme"),
    (3, 3, FREE, 0.0, 1, "hold", 3, "dwell"),
    (3, 3, ResourceSample(40, 95, 60), 0.0, 99, "hold", 3, "ram over"),
    (3, 3, ResourceSample(40, 50, 99), 0.0, 99, "hold", 3, "vram over"),
    (3, 3, ResourceSample(None, 50, 60), 0.0, 99, "hold", 3, "unreadable"),
    (3, 3, ResourceSample(100, 50, 60), 0.0, 99, "add", 4, "spare capacity"),   # 100% CPU is fine
    (3, 3, ResourceSample(40, 50, None), 0.0, 99, "add", 4, "vram n/a"),          # no GPU: never blocks
    (3, 3, FREE, None, 99, "add", 4, "no data"),                                 # no model calls yet
    (3, 3, FREE, 2.0, 99, "drop", 2, "wait"),
    (2, 2, FREE, 2.0, 99, "hold", 2, "at the floor"),
    (3, 3, FREE, 0.5, 99, "hold", 3, "between thresholds"),
    (6, 6, FREE, 0.0, 99, "hold", 6, "at the ceiling"),
    (4, 2, FREE, 0.0, 99, "hold", 4, "already free"),                                    # slots already free
])
def test_decide(target, running, sample, ratio, since, action, new_target, why):
    tick = decide(target, running, sample, ratio, since, CFG)
    assert (tick.action, tick.target) == (action, new_target), tick.reason
    assert why in tick.reason.lower()


def test_decide_reason_states_the_readings():
    tick = decide(3, 3, ResourceSample(55.5, 61.2, None), 0.1, 99, CFG)
    assert "cpu 55.5%" in tick.reason and "ram 61.2%" in tick.reason and "vram n/a" in tick.reason
    assert "queue 0.10" in tick.reason


def test_decide_clamps_to_floor_and_ceiling():
    assert decide(9, 9, FREE, 0.0, 99, CFG).target == CFG.ceiling
    assert decide(0, 0, FREE, 5.0, 99, CFG).target >= CFG.floor


# --- throughput -------------------------------------------------------------------

def stats(queue_ms, server_ms, tokens=50):
    return CallStats("ideator", "ollama", "m", queue_ms + server_ms, 100, tokens, 1, server_ms, queue_ms)


def test_throughput_queue_ratio_over_window():
    t = Throughput(window_calls=2)
    assert t.queue_ratio() is None and t.tokens_per_s() is None
    t.record(stats(1000, 1000))
    t.record(stats(3000, 1000))
    assert t.queue_ratio() == pytest.approx(2.0)
    t.record(stats(0, 2000))                                    # oldest falls out of the window
    assert t.queue_ratio() == pytest.approx(1.0)
    assert t.tokens_per_s() == pytest.approx(100 / 3.0)


def test_throughput_ignores_calls_without_server_time():
    t = Throughput(window_calls=3)
    t.record(CallStats("ideator", "ollama", "m", 10.0, 1, 1, 1))
    assert t.queue_ratio() is None


# --- the runner -------------------------------------------------------------------

class Ratio:
    """A Throughput stand-in whose queue ratio the test controls."""
    def __init__(self, value=0.0):
        self.value = value

    def queue_ratio(self):
        return self.value

    def tokens_per_s(self):
        return None


class Harness:
    def __init__(self, n=15, hold=0.03, fail=()):
        self.items = [f"agent{i}" for i in range(n)]
        self.hold, self.fail = hold, set(fail)
        self.now = self.peak = 0
        self.started, self.finished, self.cancelled = [], [], []
        self.events = []

    async def worker(self, item, checkpoint):
        self.started.append(item)
        self.now += 1
        self.peak = max(self.peak, self.now)
        try:
            await checkpoint()
            await asyncio.sleep(self.hold)
            if item in self.fail:
                raise RuntimeError("agent blew up")
            return "ok"
        except asyncio.CancelledError:
            self.cancelled.append(item)
            raise
        finally:
            self.now -= 1
            self.finished.append(item)

    async def on_event(self, kind, **payload):
        self.events.append((kind, payload))

    def ticks(self):
        return [p for k, p in self.events if k == "controller_tick"]


async def pool(h, cfg=None, sample=lambda: FREE, throughput=None):
    return await run_pool(h.items, h.worker, cfg=cfg or fast(), sample=sample,
                          throughput=throughput or Ratio(0.0), on_event=h.on_event)


@pytest.mark.anyio
async def test_never_exceeds_ceiling():
    # agents live long enough for the 4 one-step climbs (2 -> 6) even at Windows' ~15 ms timer
    # granularity: "reaches 6" is the liveness half, "never 7" the safety half
    h = Harness(n=15, hold=0.25)
    results = await pool(h)
    assert h.peak == CFG.ceiling == 6
    assert all(t["running"] <= 6 and t["target"] <= 6 for t in h.ticks())
    assert sorted(i for i, _ in results) == sorted(h.items)


@pytest.mark.anyio
async def test_starts_at_floor_and_adds_one_per_tick():
    h = Harness(n=15, hold=0.05)
    await pool(h)
    first_add = next(i for i, (k, p) in enumerate(h.events) if k == "controller_tick" and p["action"] == "add")
    assert sum(1 for k, _ in h.events[:first_add] if k == "agent_started") == CFG.floor
    targets = [t["target"] for t in h.ticks()]
    assert targets[0] <= CFG.floor + 1
    assert all(b - a <= 1 for a, b in zip(targets, targets[1:]))


@pytest.mark.anyio
async def test_hold_under_resource_pressure():
    h = Harness(n=8, hold=0.02)
    await pool(h, sample=lambda: ResourceSample(40, 95, 60))      # RAM over its limit, below extreme
    assert h.peak == CFG.floor
    assert all(t["action"] == "hold" and "ram over" in t["reason"].lower() for t in h.ticks())


@pytest.mark.anyio
async def test_drop_never_cancels_running_agents():
    h = Harness(n=12, hold=0.08)
    ratio = Ratio(0.0)

    async def raise_queue_later():
        await asyncio.sleep(0.04)
        ratio.value = 5.0                                         # agents now mostly wait on the model

    asyncio.get_running_loop().create_task(raise_queue_later())
    results = await pool(h, throughput=ratio)
    assert any(t["action"] == "drop" for t in h.ticks())
    assert h.cancelled == []                                      # lowering the target never kills anyone
    assert all(status == "ok" for _, status in results) and len(results) == 12


@pytest.mark.anyio
async def test_extreme_pauses_between_steps_only():
    """Under extreme RAM, agents stop at their next step boundary and resume when it clears;
    nothing is cancelled and no step is interrupted."""
    h = Harness(n=4, hold=0.0)
    ram = {"value": 99.0}
    passed = []

    async def worker(item, checkpoint):
        await checkpoint()                                        # step boundary
        passed.append(item)
        return "ok"
    h.worker = worker

    seen_while_extreme = []

    async def clear_later():
        await asyncio.sleep(0.05)
        seen_while_extreme.extend(passed)                         # who got past the boundary meanwhile?
        ram["value"] = 50.0

    clearing = asyncio.get_running_loop().create_task(clear_later())
    results = await pool(h, sample=lambda: ResourceSample(40, ram["value"], 60))
    await clearing
    assert seen_while_extreme == []                               # everyone held at the step boundary
    assert sorted(passed) == sorted(h.items) and all(s == "ok" for _, s in results)
    assert any(t["action"] == "pause" for t in h.ticks())


@pytest.mark.anyio
async def test_agent_failure_isolated():
    h = Harness(n=6, hold=0.01, fail={"agent2"})
    results = dict(await pool(h))
    assert results["agent2"] == "error"
    assert all(s == "ok" for i, s in results.items() if i != "agent2") and len(results) == 6
    finished = [p for k, p in h.events if k == "agent_finished"]
    assert any(p["item"] == "agent2" and p["status"] == "error" and "blew up" in p["error"] for p in finished)


@pytest.mark.anyio
async def test_every_item_runs_exactly_once():
    h = Harness(n=15, hold=0.005)
    await pool(h)
    assert sorted(h.started) == sorted(h.items) and len(h.started) == 15


@pytest.mark.anyio
async def test_floor_maintained_while_work_remains():
    h = Harness(n=10, hold=0.02)
    await pool(h, throughput=Ratio(9.0))                          # controller would love to drop
    assert h.peak == CFG.floor
    assert all(t["target"] >= CFG.floor for t in h.ticks())


@pytest.mark.anyio
async def test_cancelling_the_run_cancels_agents_and_reraises():
    """Only the operator (Ctrl-C) stops running agents — never the controller."""
    h = Harness(n=4, hold=10)
    task = asyncio.get_running_loop().create_task(pool(h))
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert sorted(h.cancelled) == sorted(h.started) and h.now == 0
