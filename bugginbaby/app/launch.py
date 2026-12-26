"""LAUNCH: validate a LAB target (defense in depth) and spawn the governed pipeline as a subprocess.

This is the one new web-triggerable surface. It adds NO authority of its own: it only starts
`python -m bugginbaby swarm <target>` as a SEPARATE process, where the governor re-governs every
request and is the real gate. It imports no governor/LabClient; `subprocess` is the single
process-spawn primitive, confined to this file. The target check here mirrors the governor's strict
shape (http(s)://<IPv4>[:port], no hostnames, no userinfo) against the configured lab subnet, so a
non-lab target is rejected before anything is spawned.
"""
import re
import subprocess
import sys
from ipaddress import IPv4Address, IPv4Network

from bugginbaby.config import load_settings

# Same strict shape the governor requires: scheme + bare IPv4 host + optional port/path. A hostname,
# userinfo (evil@ip), or a non-http scheme does not match -> rejected.
_URL = re.compile(r"(?P<scheme>https?)://(?P<host>[0-9]{1,3}(?:\.[0-9]{1,3}){3})(?::(?P<port>[0-9]{1,5}))?"
                  r"(?P<path>/[\x21-\x7e]*)?", re.ASCII | re.IGNORECASE)


class NotALabTarget(ValueError):
    """Raised when a launch target is not an http(s)://<IPv4> on the sealed lab subnet."""


def validate_lab_target(target: str, subnet: IPv4Network | None = None) -> IPv4Address:
    """Return the target IP iff `target` is http(s)://<IPv4>[:port][/path] on the lab subnet; else raise
    NotALabTarget. Defense in depth only — the governor in the spawned child is the real gate. No governor
    import; the subnet defaults to Settings.lab_subnet (read from config, no network)."""
    if subnet is None:
        subnet = load_settings().lab_subnet
    m = _URL.fullmatch((target or "").strip())
    if not m:
        raise NotALabTarget("target must be http(s)://<IPv4>[:port][/path] (no hostname, no userinfo)")
    try:
        ip = IPv4Address(m["host"])
    except ValueError:
        raise NotALabTarget("host must be a valid IPv4 literal")
    if ip not in subnet:
        raise NotALabTarget(f"{ip} is outside the lab subnet {subnet}")
    return ip


def build_command(target: str, roster: str | None = None, max_requests: int | None = None) -> list[str]:
    """The standard governed pipeline command: `python -m bugginbaby swarm <target> [--roster R]
    [--max-requests N]` — both are existing swarm CLI flags, so run config adds no core change.

    From source, sys.executable is the Python interpreter. Inside a PyInstaller bundle it is the app
    executable, which can't take `-m`; there the launcher re-invokes the same exe as `<exe> pipeline swarm …`
    and the entrypoint delegates `pipeline …` to the governed CLI (bugginbaby.__main__) in that child."""
    if getattr(sys, "frozen", False):
        base = [sys.executable, "pipeline"]            # the frozen exe's governed-CLI passthrough
    else:
        base = [sys.executable, "-m", "bugginbaby"]
    cmd = base + ["swarm", target]
    if roster:
        cmd += ["--roster", str(roster)]
    if max_requests is not None:
        cmd += ["--max-requests", str(int(max_requests))]
    return cmd


def launch_run(target: str, roster: str | None = None, subnet: IPv4Network | None = None, cwd=None,
               max_requests: int | None = None) -> dict:
    """Validate the target is a lab target, then spawn the governed pipeline as a SEPARATE process.
    Raises NotALabTarget (before any spawn) for a non-lab target. Returns {pid, cmd}."""
    validate_lab_target(target, subnet)
    cmd = build_command(target, roster, max_requests)
    proc = subprocess.Popen(cmd, cwd=str(cwd) if cwd else None)
    _RUNNING[proc.pid] = proc
    return {"pid": proc.pid, "cmd": cmd}


# Children THIS process spawned, so the UI can report status and STOP them. Lifecycle only — it grants no
# new authority: is_running/terminate_run reach ONLY our own children (the governor in each child is still
# the gate), and terminate uses subprocess.Popen.terminate (no extra import / allowlist entry).
_RUNNING: dict[int, subprocess.Popen] = {}


def is_running(pid: int) -> bool:
    """True iff a child this app spawned with `pid` is still alive."""
    p = _RUNNING.get(pid)
    return bool(p and p.poll() is None)


def terminate_run(pid: int) -> bool:
    """Terminate a child this app spawned (Popen.terminate). True iff it was alive and was signalled;
    False for an unknown or already-exited pid — it never reaches a process this app did not start."""
    p = _RUNNING.get(pid)
    if p is not None and p.poll() is None:
        p.terminate()
        return True
    return False


# --- #15 auto-sign watcher: ONE singleton that signs finished runs while the app is up -------------
_WATCHER: dict = {"proc": None}


def ensure_watcher() -> bool:
    """Spawn ONE `python -m tools.transcript watch` (idempotent singleton) when the auto_sign setting is
    on, so a finished run gets its tamper-evident signature with no manual step. Returns True iff a watcher
    is (now) running. Uses the EXISTING subprocess primitive -> no new import and no test_labclient
    allowlist entry; the cryptography import stays in tools/, never in bugginbaby/. Source-only (a frozen
    exe cannot take `-m`); never raises."""
    if getattr(sys, "frozen", False) or not load_settings().auto_sign:
        return False
    p = _WATCHER["proc"]
    if p is not None and p.poll() is None:
        return True                                  # one already running
    try:
        _WATCHER["proc"] = subprocess.Popen([sys.executable, "-m", "tools.transcript", "watch"])
        return True
    except OSError:
        return False
