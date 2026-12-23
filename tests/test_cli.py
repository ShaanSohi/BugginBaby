from ipaddress import IPv4Address

import pytest

from bugginbaby import __main__ as cli
from bugginbaby.governor import Decision, Mode


def fake_govern(mode):
    return lambda target: Decision(mode, target, IPv4Address("172.30.0.10"), "because")


@pytest.mark.parametrize("mode, code", [(Mode.LAB, 0), (Mode.REFUSE, 2)])
def test_govern_exit_codes(monkeypatch, capsys, mode, code):
    monkeypatch.setattr(cli, "govern", fake_govern(mode))
    assert cli.main(["govern", "172.30.0.10"]) == code
    out = capsys.readouterr().out
    assert mode.value.upper() in out and "because" in out


def test_usage_error_is_not_lab():
    with pytest.raises(SystemExit) as e:
        cli.main([])
    assert e.value.code != 0


def test_confer_handles_llmerror_gracefully(monkeypatch, capsys, tmp_path):
    """#6: a model failure during the Conference degrades to a clean exit 1, not a traceback."""
    import asyncio

    from bugginbaby import conference
    from bugginbaby.llm import LLMError
    from bugginbaby.store import Store

    monkeypatch.setenv("BUGGINBABY_DATA", str(tmp_path))

    async def seed():
        async with await Store.open(tmp_path) as s:
            rid = await s.start_run("http://172.30.0.10:3000/")
            await s.event(rid, "run_started", "swarm")
            return rid

    rid = asyncio.run(seed())

    async def boom(*a, **k):
        raise LLMError("model output truncated")

    monkeypatch.setattr(conference, "run_conference", boom)
    assert cli.main(["confer", rid]) == 1
    assert "model" in capsys.readouterr().out.lower()
