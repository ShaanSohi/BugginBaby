"""Task 3 (Gate 2): the field executor is a structurally-inert refusing stub.

The field executor is selected for ANY non-LAB target (see `select_executor`, Task 2). The milestone's
rule is that escalation is ABSENT on the field path as a property of the code's SHAPE — not a promise to
split exploitation out "later". So two tests, mirroring the allowlist test in `test_labclient.py`:

- a behavioural one: `execute(...)` refuses, makes zero requests, and never raises;
- a structural one: AST-walk the `FieldExecutor` class body and assert it contains ZERO of the building
  blocks of an attack — a `.send`/`.get` call, any `LabClient` reference, any `for`/`while` loop, any
  `asyncio.to_thread`. If someone ever grows field-mode exploitation in this class, this test fails.
"""
import ast
import asyncio
from pathlib import Path

from bugginbaby.executor import ExecutionResult, FieldExecutor

PKG = Path(__file__).resolve().parent.parent / "bugginbaby"
SRC = (PKG / "executor.py").read_text(encoding="utf-8")


def _field_executor_node() -> ast.ClassDef:
    for node in ast.walk(ast.parse(SRC)):
        if isinstance(node, ast.ClassDef) and node.name == "FieldExecutor":
            return node
    raise AssertionError("FieldExecutor class not found in bugginbaby/executor.py")


def test_field_executor_refuses():
    """The stub reports a terminal refusal with zero requests, and does not raise doing it."""
    result = asyncio.run(FieldExecutor().execute("run-1", None, None, store=None))
    assert isinstance(result, ExecutionResult)
    assert result.outcome == "refused"
    assert result.requests == 0


def test_field_executor_has_no_exploitation_code():
    """Escalation-absence gate: the `FieldExecutor` class body contains none of the shapes an attack
    is built from. Strict — any one of them present fails the test."""
    cls = _field_executor_node()
    bad_attr_calls, labclient_refs, loops, to_thread = [], [], [], []
    for node in ast.walk(cls):
        # a `.send(...)` / `.get(...)` call (an Attribute used as a call's func)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in {"send", "get"}:
            bad_attr_calls.append(node.func.attr)
        # any reference to LabClient, as a bare name (LabClient) or an attribute (x.LabClient)
        if isinstance(node, ast.Name) and node.id == "LabClient":
            labclient_refs.append(node.id)
        if isinstance(node, ast.Attribute) and node.attr == "LabClient":
            labclient_refs.append(node.attr)
        # any request loop
        if isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
            loops.append(type(node).__name__)
        # asyncio.to_thread — the off-event-loop escape hatch
        if isinstance(node, ast.Attribute) and node.attr == "to_thread":
            to_thread.append(node.attr)
    assert bad_attr_calls == [], f"FieldExecutor must not call .send/.get: {bad_attr_calls}"
    assert labclient_refs == [], f"FieldExecutor must not reference LabClient: {labclient_refs}"
    assert loops == [], f"FieldExecutor must contain no for/while loop: {loops}"
    assert to_thread == [], f"FieldExecutor must not use asyncio.to_thread: {to_thread}"
