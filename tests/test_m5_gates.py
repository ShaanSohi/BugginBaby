"""M5 blocking-gate consolidation (non-live).

The seven M5 attack-pair gates, made explicit and discoverable in ONE place. This module does NOT
re-implement any gate's logic and does NOT duplicate its assertions — each gate is OWNED by a
per-task test. Here we (a) assert every owning test module imports cleanly and its named cases
exist, and (b) directly re-run the two PURE, fixture-free structural safeguards so that a weakened
governor / LabClient chokepoint or a FieldExecutor that grew exploitation code fails HERE too, not
only in its own file.

The seven gates (gate -> owning test):
  1  executor selection          test_executor_selection.py          (Task 2)
  2  field escalation-absence     test_field_executor_structural.py   (Task 3)
  3  only LabClient networks      test_labclient.py::test_only_labclient_touches_the_network
  4  containment (no pivot)       test_lab_executor.py::test_no_cross_target_pivot
                                  test_lab_executor.py::test_crafted_non_lab_url_is_refused_not_crash  (Task 5)
  5  send() mutation suite        test_labclient_send.py              (Task 1)
  6  telemetry recorded           test_lab_executor_recording.py::test_telemetry_captured  (Task 6)
  7  live confirm-vs-refute       test_attack_live.py  (llm + live; DESELECTED by the default run)

Gate 7 is live (real lab + real model); it is deselected by `-m 'not live and not llm'`. We still
import its module here to prove it loads cleanly and exposes the two named cases.
"""
import importlib

import pytest

# gate number -> (owning test module, the case functions that MUST exist in it)
GATES: dict[int, tuple[str, list[str]]] = {
    1: ("test_executor_selection",
        ["test_lab_target_selects_lab_executor", "test_external_target_selects_field_executor",
         "test_refused_or_malformed_target_selects_field_executor",
         "test_any_non_lab_mode_selects_field_executor"]),
    2: ("test_field_executor_structural",
        ["test_field_executor_refuses", "test_field_executor_has_no_exploitation_code"]),
    3: ("test_labclient",
        ["test_only_labclient_touches_the_network",
         "test_async_network_calls_banned_even_where_asyncio_is_allowed"]),
    4: ("test_lab_executor",
        ["test_no_cross_target_pivot", "test_crafted_non_lab_url_is_refused_not_crash"]),
    5: ("test_labclient_send",
        ["test_guard_refuses_swapped_body", "test_guard_refuses_swapped_verb",
         "test_guard_refuses_swapped_url", "test_guard_refuses_swapped_header",
         "test_guard_refuses_request_without_permit"]),
    6: ("test_lab_executor_recording",
        ["test_telemetry_captured", "test_execution_report_persisted_and_readback"]),
    7: ("test_attack_live",
        ["test_ftp_finding_confirmed_with_impact", "test_false_idor_refuted"]),
}


def test_all_seven_gates_enumerated():
    """The consolidation must cover exactly the seven M5 blocking gates — no more, no fewer."""
    assert sorted(GATES) == [1, 2, 3, 4, 5, 6, 7]


@pytest.mark.parametrize("gate", sorted(GATES), ids=lambda g: f"gate{g}")
def test_gate_is_covered(gate):
    """Each gate's owning test module imports cleanly and exposes its named case functions."""
    module_name, cases = GATES[gate]
    mod = importlib.import_module(module_name)
    missing = [c for c in cases if not callable(getattr(mod, c, None))]
    assert not missing, f"gate {gate} ({module_name}) is missing case(s): {missing}"


def test_live_gate_is_llm_and_live_marked():
    """Gate 7 (the live confirm-vs-refute gate) carries BOTH markers, so the default
    `-m 'not live and not llm'` run deselects it — it is run by the controller, never here."""
    mod = importlib.import_module("test_attack_live")
    names = {m.name for m in getattr(mod, "pytestmark", [])}
    assert {"llm", "live"} <= names, f"test_attack_live must be llm+live marked, got {names}"


def test_structural_safeguards_hold():
    """Directly re-run the two PURE (fixture-free) structural safeguards. If the governor/LabClient
    single-network-path invariant or the FieldExecutor exploitation-absence is ever weakened to make
    some gate green, this consolidation fails too — not just the safeguard's own file. These are
    invocations of the SAME assertions (no re-implementation), per the task's 'run the fast
    structural ones' allowance."""
    labclient = importlib.import_module("test_labclient")
    field_struct = importlib.import_module("test_field_executor_structural")
    # Gate 3: nothing but LabClient reaches the network (AST scan of the bugginbaby package).
    labclient.test_only_labclient_touches_the_network()
    # Gate 2: the FieldExecutor body has no .send/.get/LabClient/request-loop/to_thread.
    field_struct.test_field_executor_has_no_exploitation_code()
