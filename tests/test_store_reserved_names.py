"""Windows reserved-name audit of Store filename generation (follow-up 2026-11-08).

A target that slugs to a Windows device name (CON, PRN, AUX, NUL, COM1-9,
LPT1-9), or an agent whose filename stem is one, could break path handling on
Windows. This exercises the REAL code path (save_report writes the .md mirror +
the DB path row, reports() reads the body back) end to end. If any reserved
name makes save_report raise or lose the report, that is a real defect to fix
in _slug / filename generation. If they all round-trip, this stays as coverage.
"""
import pytest

from bugginbaby.store import Store

pytestmark = pytest.mark.anyio

RESERVED = ["con", "prn", "aux", "nul", "com1", "com5", "com9", "lpt1", "lpt9", "CON", "NUL", "Com1"]


def _report(target, vc="x"):
    return {"target": target, "vuln_class": vc, "persona": "y", "hypothesis": "h" * 12,
            "reasoning": "r" * 20, "confidence": 0.5, "observed_evidence": ["GET / 200"],
            "affected_endpoints": ["/"]}


@pytest.mark.parametrize("name", RESERVED)
async def test_reserved_name_target_roundtrips(tmp_path, name):
    """A report whose target slugs to a reserved device name must save and read back."""
    store = await Store.open(tmp_path)
    try:
        run_id = await store.start_run(f"http://{name}/")
        path = await store.save_report(run_id, "x.y", _report(name))
        assert path.exists(), f"target={name!r}: mirror file not written"
        got = await store.reports(run_id)
        assert any(r.get("target") == name for r in got), f"target={name!r}: report lost on read-back"
    finally:
        await store.close()


@pytest.mark.parametrize("agent", ["con", "nul", "prn", "aux", "com1", "lpt1"])
async def test_reserved_name_agent_roundtrips(tmp_path, agent):
    """An agent whose .md filename stem is a reserved device name must save and read back."""
    store = await Store.open(tmp_path)
    try:
        run_id = await store.start_run("http://172.30.0.10:3000/")
        path = await store.save_report(run_id, agent, _report("http://172.30.0.10:3000/", vc=agent))
        assert path.exists(), f"agent={agent!r}: mirror file {path.name} not written"
        got = await store.reports(run_id)
        assert len(got) == 1, f"agent={agent!r}: report lost on read-back"
    finally:
        await store.close()
