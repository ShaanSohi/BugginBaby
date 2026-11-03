"""The governor: the single chokepoint deciding whether a target may be touched (DESIGN §9).

Default-deny. A target is LAB only if every check below passes; anything else,
including any error, is REFUSE. There is deliberately no field tier yet (milestone 8).
"""
import logging
from dataclasses import dataclass
from enum import Enum
from ipaddress import IPv4Address
from urllib.parse import urlsplit

from bugginbaby.config import Settings, load_settings
from bugginbaby.lab import LabNet, inspect_labnet

log = logging.getLogger(__name__)


class Mode(Enum):
    LAB = "lab"
    REFUSE = "refuse"


@dataclass(frozen=True)
class Decision:
    mode: Mode
    target: str
    ip: IPv4Address | None
    reason: str


def _host_ip(target: str) -> IPv4Address:
    """Extract the target's host as an IPv4 literal. Hostnames are never resolved."""
    target = target.strip()
    host = target
    if "://" in target:
        parts = urlsplit(target)
        if parts.scheme not in ("http", "https"):
            raise ValueError(f"scheme {parts.scheme!r} not allowed")
        parts.port  # raises ValueError on a malformed port
        host = parts.hostname or ""
    return IPv4Address(host)  # strict: rejects names, decimal/octal/hex forms, IPv6, trailing dots


def decide(target: str, settings: Settings, labnet: LabNet | None) -> Decision:
    def refuse(reason: str, ip: IPv4Address | None = None) -> Decision:
        return Decision(Mode.REFUSE, target, ip, reason)

    if labnet is None:
        return refuse(f"lab network {settings.lab_network!r} not found or docker unavailable")
    if not labnet.internal:
        return refuse(f"lab network {settings.lab_network!r} is not sealed (internal: false)")
    if labnet.subnet != settings.lab_subnet:
        return refuse(f"subnet drift: config {settings.lab_subnet} vs docker {labnet.subnet}")
    try:
        ip = _host_ip(target)
    except ValueError as e:
        return refuse(f"target host must be an IPv4 literal on labnet ({e})")
    if ip not in labnet.subnet:
        return refuse(f"{ip} is outside lab subnet {labnet.subnet}", ip)
    if ip not in labnet.target_ips:
        return refuse(f"{ip} is in the lab subnet but not a running, registered lab target", ip)
    return Decision(Mode.LAB, target, ip, f"{ip} is a registered lab target on sealed {settings.lab_network} ({labnet.subnet})")


def govern(target: str) -> Decision:
    """Decide against live Docker state. Never raises: any failure is a refusal."""
    try:
        settings = load_settings()
        decision = decide(target, settings, inspect_labnet(settings.lab_network))
    except Exception as e:  # boundary catch-all: fail safe, never fail open
        decision = Decision(Mode.REFUSE, target, None, f"governor error: {type(e).__name__}: {e}")
    log.info("governor %s %r: %s", decision.mode.value, target, decision.reason)
    return decision
