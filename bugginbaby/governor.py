"""The governor: the single chokepoint deciding whether a target may be touched (DESIGN §9).

Default-deny. A target is LAB only if every check below passes; anything else,
including any error, is REFUSE. There is deliberately no field tier yet (milestone 8).

A LAB decision is an AUTHORIZATION, not a route. On Docker Desktop the labnet address is
not reachable from the host, and the host's routing table may send it out to the LAN.
Nothing may connect to Decision.ip/url from the host until milestone 2 settles how lab
traffic reaches labnet (see the plan's open decision). Never cache a Decision: re-govern.
"""
import logging
import re
from dataclasses import dataclass
from enum import Enum
from ipaddress import IPv4Address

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
    url: str | None = None  # canonical URL rebuilt from parsed parts; never the raw target


# Exact shapes only. A general URL parser is not used: parsers disagree on userinfo, `\`,
# `%40`, tabs, etc. (urlsplit reads http://evil\@172.30.0.10/ as 172.30.0.10; curl and
# browsers connect to evil). The netloc must be precisely IPv4[:port]; nothing else.
_BARE = re.compile(r"[0-9.]+", re.ASCII)
_URL = re.compile(
    r"(?P<scheme>https?)://(?P<host>[0-9.]+)(?::(?P<port>[0-9]{1,5}))?"
    r"(?P<path>/[\x21-\x5b\x5d-\x7e]*)?",  # printable ASCII except backslash
    re.ASCII | re.IGNORECASE,
)


def _parse(target: str) -> tuple[IPv4Address, str | None]:
    """Return (ip, canonical_url). Bare IPs have no URL. Hostnames are never resolved."""
    if _BARE.fullmatch(target):
        return IPv4Address(target), None  # strict: rejects decimal/octal/hex forms, trailing dots
    m = _URL.fullmatch(target)
    if not m:
        raise ValueError("expected http(s)://<IPv4>[:port][/path] with no userinfo")
    ip = IPv4Address(m["host"])
    port = ""
    if m["port"]:
        if not 1 <= int(m["port"]) <= 65535:
            raise ValueError(f"port {m['port']} out of range")
        port = f":{int(m['port'])}"
    return ip, f"{m['scheme'].lower()}://{ip}{port}{m['path'] or '/'}"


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
        ip, url = _parse(target)
    except ValueError as e:
        return refuse(f"target host must be an IPv4 literal on labnet ({e})")
    if ip not in labnet.subnet:
        return refuse(f"{ip} is outside lab subnet {labnet.subnet}", ip)
    if ip not in labnet.target_ips:
        return refuse(f"{ip} is in the lab subnet but not a running, registered lab target", ip)
    return Decision(Mode.LAB, target, ip, f"{ip} is a registered lab target on sealed {settings.lab_network} ({labnet.subnet})", url)


def govern(target: str) -> Decision:
    """Decide against live Docker state. Never raises: any failure is a refusal."""
    try:
        settings = load_settings()
        decision = decide(target, settings, inspect_labnet(settings.lab_network))
    except Exception as e:  # boundary catch-all: fail safe, never fail open
        decision = Decision(Mode.REFUSE, target, None, f"governor error: {type(e).__name__}: {e}")
    log.info("governor %s %r: %s", decision.mode.value, target, decision.reason)
    return decision
