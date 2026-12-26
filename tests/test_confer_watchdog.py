"""#13: the confer watchdog (bugginbaby.__main__._confer_watchdog).

Run the Conference to COMPLETION while it makes forward progress; intervene ONLY on a genuine STALL
(no stored-event progress within the window AND the model backend is unresponsive). A stall is a COVERAGE
outcome (the run reaches no terminal) -- the confirm bar is NEVER bypassed; a confer error still surfaces.
"""
import asyncio

import pytest

from bugginbaby.__main__ import _confer_watchdog
from bugginbaby.llm import LLMError


class FakeStore:
    """len(events(run_id)) is the progress signal the watchdog polls; event() records (confer_stalled)."""
    def __init__(self):
        self.count = 0
        self.recorded = []

    async def events(self, run_id):
        return list(range(self.count))

    async def event(self, run_id, kind, agent, **payload):
        self.recorded.append((kind, payload))


def _stalled(store):
    return any(k == "confer_stalled" for k, _ in store.recorded)


def test_watchdog_completes_while_progressing():
    store = FakeStore()

    async def fake_run(run_id, *, store):
        for _ in range(3):
            await asyncio.sleep(0.03)
            store.count += 1                         # forward progress each poll
        return "RESULT"

    async def go():
        return await _confer_watchdog("r", store, run_conference=fake_run, ping=lambda: True,
                                      stall_window=0.3, poll=0.02, ceiling=100)

    result, status = asyncio.run(go())
    assert status == "completed" and result == "RESULT"
    assert not _stalled(store)


def test_watchdog_aborts_on_stall_when_backend_wedged():
    store = FakeStore()

    async def fake_hang(run_id, *, store):
        await asyncio.Event().wait()                 # never progresses (a wedge)

    async def go():
        return await _confer_watchdog("r", store, run_conference=fake_hang, ping=lambda: False,
                                      stall_window=0.1, poll=0.02, ceiling=100)

    result, status = asyncio.run(go())
    assert status == "stalled" and result is None
    assert _stalled(store)                           # honest 'confer_stalled' accounting recorded


def test_watchdog_does_not_abort_a_slow_but_healthy_confer():
    store = FakeStore()

    async def fake_slow(run_id, *, store):
        await asyncio.sleep(0.25)                     # a long no-progress stretch (> stall_window)
        store.count += 1
        return "RESULT"

    async def go():
        return await _confer_watchdog("r", store, run_conference=fake_slow, ping=lambda: True,
                                      stall_window=0.08, poll=0.02, ceiling=100)

    result, status = asyncio.run(go())
    assert status == "completed" and result == "RESULT"   # ping healthy -> slow, not stalled; no false abort
    assert not _stalled(store)


def test_watchdog_propagates_llmerror_never_masks_it():
    store = FakeStore()

    async def fake_err(run_id, *, store):
        raise LLMError("confer model failure")

    async def go():
        return await _confer_watchdog("r", store, run_conference=fake_err, ping=lambda: True,
                                      stall_window=1.0, poll=0.02, ceiling=100)

    with pytest.raises(LLMError):                    # #5 fail-closed: a confer error surfaces, never a bypassed bar
        asyncio.run(go())
