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
