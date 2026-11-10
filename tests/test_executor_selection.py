"""Task 2: the governor-mode -> executor selection seam.

`select_executor` is the ONLY place the attack pair is chosen, and it is chosen by the governor's
mode for the target, never by anything the target or a report says. `Mode.LAB` -> the lab executor;
ANY other mode (today `Mode.REFUSE`, a future `Mode.FIELD` in M8) -> the field refusing stub. An
external target can therefore only ever get the field stub.

The concrete executors do not exist yet (FieldExecutor = Task 3, LabExecutor = Task 5), so these
tests INJECT sentinel executors and a fake `govern`, exercising the seam in isolation. They assert
the seam returns the INJECTED executor for each mode — identity, not a constructed default.
"""
from types import SimpleNamespace

from bugginbaby.executor import Executor, ExecutionResult, Outcome, select_executor
from bugginbaby.governor import Mode

# unique sentinels: `is` identity proves which branch fired
LAB = object()
FIELD = object()


def _govern(mode):
    """A fake governor: never dials Docker, just reports the mode we want to test."""
    return lambda target: SimpleNamespace(mode=mode, target=target, reason="fake")


def test_lab_target_selects_lab_executor():
    chosen = select_executor("172.30.0.10", govern=_govern(Mode.LAB), lab=LAB, field=FIELD)
    assert chosen is LAB


def test_external_target_selects_field_executor():
    # An out-of-lab target governs to REFUSE, so the seam hands back the field stub, never the lab.
    chosen = select_executor("8.8.8.8", govern=_govern(Mode.REFUSE), lab=LAB, field=FIELD)
    assert chosen is FIELD


def test_refused_or_malformed_target_selects_field_executor():
    chosen = select_executor("not-a-url", govern=_govern(Mode.REFUSE), lab=LAB, field=FIELD)
    assert chosen is FIELD


def test_any_non_lab_mode_selects_field_executor():
    """The invariant is 'LAB -> lab, everything else -> field', not 'REFUSE -> field'. A future
    non-LAB mode (e.g. M8's FIELD) must still route to the field stub, so the default is field."""
    future = SimpleNamespace(value="field")  # a mode object that is not Mode.LAB
    chosen = select_executor("x", govern=lambda t: SimpleNamespace(mode=future), lab=LAB, field=FIELD)
    assert chosen is FIELD


def test_execution_result_is_the_frozen_shape():
    """ExecutionResult carries exactly the brief's fields and is frozen (an executor cannot be
    mutated after it reports its verdict)."""
    r = ExecutionResult(run_id="r1", cluster_id="c1", outcome="refused", impact_grade=None,
                        success_signal="n/a", evidence=[], telemetry={}, requests=0, reason="why")
    assert (r.run_id, r.cluster_id, r.outcome, r.requests) == ("r1", "c1", "refused", 0)
    try:
        r.outcome = "confirmed"  # type: ignore[misc]
    except Exception as e:
        assert type(e).__name__ == "FrozenInstanceError"
    else:
        raise AssertionError("ExecutionResult must be frozen")


def test_outcome_includes_refused_and_executor_protocol_is_importable():
    assert "refused" in getattr(Outcome, "__args__", ())
    assert hasattr(Executor, "execute")
