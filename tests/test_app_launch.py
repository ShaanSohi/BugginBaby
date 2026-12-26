"""LAUNCH target-validation + spawn (bugginbaby/app/launch.py, M-APP step 7).

The launcher is the one new web-triggerable surface. It must REJECT any non-lab target before spawning
(defense in depth; the governor in the child is the real gate) and it must spawn only the standard
governed pipeline (`python -m bugginbaby swarm …`). It imports no governor/LabClient.
"""
from ipaddress import IPv4Network

import pytest

from bugginbaby.app import launch

LAB = IPv4Network("172.30.0.0/24")


def test_validate_accepts_a_lab_target():
    ip = launch.validate_lab_target("http://172.30.0.10:3000/", subnet=LAB)
    assert str(ip) == "172.30.0.10"


@pytest.mark.parametrize("bad", [
    "http://8.8.8.8/",                       # public IP
    "http://10.0.0.1/",                      # private but out of the lab subnet
    "http://evil.com/",                      # hostname, never resolved
    "http://evil@172.30.0.10/",              # userinfo trick (host must be a bare IPv4)
    "ftp://172.30.0.10/",                    # non-http scheme
    "https://172.30.0.10.evil.com/",         # not a bare IPv4 host
    "172.30.0.10",                           # bare IP, not a URL to launch
    "", "   ",
])
def test_validate_rejects_non_lab_targets(bad):
    with pytest.raises(launch.NotALabTarget):
        launch.validate_lab_target(bad, subnet=LAB)


def test_build_command_is_the_governed_swarm():
    assert launch.build_command("http://172.30.0.10:3000/", roster="config/roster.yaml")[1:] == [
        "-m", "bugginbaby", "swarm", "http://172.30.0.10:3000/", "--roster", "config/roster.yaml"]


def test_build_command_uses_pipeline_passthrough_when_frozen(monkeypatch):
    monkeypatch.setattr(launch.sys, "frozen", True, raising=False)
    cmd = launch.build_command("http://172.30.0.10:3000/")
    assert cmd[1:] == ["pipeline", "swarm", "http://172.30.0.10:3000/"]    # frozen exe can't take -m


def test_entrypoint_passthrough_is_inert_for_the_ui_boot(monkeypatch):
    """The UI boot (no 'pipeline' arg) must NOT take the passthrough branch (which would import the
    governed CLI). Only a `<exe> pipeline …` child does."""
    from bugginbaby.app import __main__ as entry
    monkeypatch.setattr(entry.sys, "argv", ["bugginbaby-app"])
    assert entry._run_pipeline_passthrough() is False


def test_launch_run_rejects_before_spawning(monkeypatch):
    calls = []
    monkeypatch.setattr(launch.subprocess, "Popen", lambda *a, **k: calls.append(a) or (_ for _ in ()).throw(
        AssertionError("Popen must not be called for a rejected target")))
    with pytest.raises(launch.NotALabTarget):
        launch.launch_run("http://8.8.8.8/", subnet=LAB)
    assert calls == []                                        # never spawned


def test_launch_run_spawns_governed_pipeline_for_a_lab_target(monkeypatch):
    seen = {}

    class FakeProc:
        pid = 4321

    def fake_popen(cmd, **kw):
        seen["cmd"] = cmd
        return FakeProc()

    monkeypatch.setattr(launch.subprocess, "Popen", fake_popen)
    out = launch.launch_run("http://172.30.0.10:3000/", roster="config/roster.yaml", subnet=LAB)
    assert out["pid"] == 4321
    assert seen["cmd"][1:4] == ["-m", "bugginbaby", "swarm"]
    assert "http://172.30.0.10:3000/" in seen["cmd"]


# --- run lifecycle (B2): track launched children, report status, STOP (terminate the subprocess) ---

class _FakeProc:
    """A spawned child: alive until terminate(); poll() returns None while alive, else its exit code."""
    def __init__(self, pid):
        self.pid = pid
        self._alive = True

    def poll(self):
        return None if self._alive else 0

    def terminate(self):
        self._alive = False


def test_launch_run_registers_the_child_as_running(monkeypatch):
    launch._RUNNING.clear()
    monkeypatch.setattr(launch.subprocess, "Popen", lambda *a, **k: _FakeProc(1010))
    out = launch.launch_run("http://172.30.0.10:3000/", subnet=LAB)
    assert launch.is_running(out["pid"]) is True


def test_terminate_run_stops_a_running_child(monkeypatch):
    launch._RUNNING.clear()
    monkeypatch.setattr(launch.subprocess, "Popen", lambda *a, **k: _FakeProc(2020))
    pid = launch.launch_run("http://172.30.0.10:3000/", subnet=LAB)["pid"]
    assert launch.terminate_run(pid) is True          # was alive -> signalled
    assert launch.is_running(pid) is False            # now stopped


def test_terminate_run_is_a_noop_for_unknown_or_dead(monkeypatch):
    launch._RUNNING.clear()
    assert launch.terminate_run(999999) is False      # never launched here -> no authority, no-op
    monkeypatch.setattr(launch.subprocess, "Popen", lambda *a, **k: _FakeProc(3030))
    pid = launch.launch_run("http://172.30.0.10:3000/", subnet=LAB)["pid"]
    launch.terminate_run(pid)
    assert launch.terminate_run(pid) is False         # already stopped -> no-op


# --- run config (B): the launcher carries roster + request budget to the governed swarm ---

def test_build_command_includes_budget_when_given():
    cmd = launch.build_command("http://172.30.0.10:3000/", roster="config/roster.yaml", max_requests=10)
    assert cmd[1:] == ["-m", "bugginbaby", "swarm", "http://172.30.0.10:3000/",
                       "--roster", "config/roster.yaml", "--max-requests", "10"]


def test_build_command_omits_budget_when_none():
    assert "--max-requests" not in launch.build_command("http://172.30.0.10:3000/")


def test_launch_run_forwards_roster_and_budget(monkeypatch):
    launch._RUNNING.clear()
    seen = {}

    def fake_popen(cmd, **k):
        seen["cmd"] = cmd
        return _FakeProc(4040)

    monkeypatch.setattr(launch.subprocess, "Popen", fake_popen)
    launch.launch_run("http://172.30.0.10:3000/", roster="config/roster.yaml", max_requests=8, subnet=LAB)
    assert "--roster" in seen["cmd"] and "config/roster.yaml" in seen["cmd"]
    assert "--max-requests" in seen["cmd"] and "8" in seen["cmd"]


# --- #15 auto-sign watcher: launch.py spawns ONE singleton via the EXISTING subprocess primitive ---

def test_ensure_watcher_spawns_one_singleton(monkeypatch):
    launch._WATCHER["proc"] = None
    spawns = []
    monkeypatch.setattr(launch.sys, "frozen", False, raising=False)
    monkeypatch.setattr(launch.subprocess, "Popen", lambda cmd, **k: spawns.append(cmd) or _FakeProc(2020))
    assert launch.ensure_watcher() is True
    assert launch.ensure_watcher() is True                      # idempotent -> no second spawn
    assert len(spawns) == 1
    assert spawns[0][1:] == ["-m", "tools.transcript", "watch"]  # python -m tools.transcript watch


def test_ensure_watcher_respects_auto_sign_off(monkeypatch):
    from bugginbaby.config import load_settings as _ls
    launch._WATCHER["proc"] = None
    spawns = []
    monkeypatch.setattr(launch.sys, "frozen", False, raising=False)
    monkeypatch.setattr(launch, "load_settings", lambda: _ls({"BUGGINBABY_AUTO_SIGN": "off"}))
    monkeypatch.setattr(launch.subprocess, "Popen", lambda *a, **k: spawns.append(a) or _FakeProc(1))
    assert launch.ensure_watcher() is False
    assert spawns == []


def test_ensure_watcher_skips_when_frozen(monkeypatch):
    launch._WATCHER["proc"] = None
    spawns = []
    monkeypatch.setattr(launch.sys, "frozen", True, raising=False)
    monkeypatch.setattr(launch.subprocess, "Popen", lambda *a, **k: spawns.append(a) or _FakeProc(1))
    assert launch.ensure_watcher() is False                     # frozen exe can't -m -> no spawn
    assert spawns == []
