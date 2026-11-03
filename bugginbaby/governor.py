"""The governor: the single chokepoint deciding whether a target may be touched (DESIGN §9).

Default-deny. A target is LAB only if every check below passes; anything else,
including any error, is REFUSE. There is deliberately no field tier yet (milestone 8).

Two jobs (CHAT_REFERENCE §19, Option 1): AUTHORIZE the target, and return the ONE safe
address to dial — Decision.endpoint, the loopback gateway. Never dial Decision.ip/url:
on Docker Desktop the host can't reach labnet and may route 172.30.0.0/24 to the LAN.
Never cache a Decision; LabClient re-governs on every request.
"""
import logging
import re
from dataclasses import dataclass
from enum import Enum
from ipaddress import IPv4Address

from bugginbaby.config import Settings, load_settings
from bugginbaby.lab import LOOPBACK, LabNet, inspect_labnet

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
    url: str | None = None       # canonical target URL rebuilt from parsed parts; never the raw input
    endpoint: str | None = None  # the ONLY address that may be dialled (loopback gateway); LAB + URL only
    port: int | None = None      # the target's effective service port; LAB + URL only


# Exact shapes only. A general URL parser is not used: parsers disagree on userinfo, `\`,
# `%40`, tabs, etc. (urlsplit reads http://evil\@172.30.0.10/ as 172.30.0.10; curl and
# browsers connect to evil). The netloc must be precisely IPv4[:port]; nothing else.
_BARE = re.compile(r"[0-9.]+", re.ASCII)
_URL = re.compile(
    r"(?P<scheme>https?)://(?P<host>[0-9.]+)(?::(?P<port>[0-9]{1,5}))?"
    r"(?P<path>/[\x21-\x5b\x5d-\x7e]*)?",  # printable ASCII except backslash
    re.ASCII | re.IGNORECASE,
)
_DEFAULT_PORT = {"http": 80, "https": 443}


@dataclass(frozen=True)
class _Url:
    scheme: str
    port: int           # effective port (scheme default when not given)
    explicit_port: bool
    path: str           # always starts with "/", may carry ?query


def _parse(target: str) -> tuple[IPv4Address, _Url | None]:
    """Return (ip, url parts). Bare IPs have no URL. Hostnames are never resolved."""
    if _BARE.fullmatch(target):
        return IPv4Address(target), None  # strict: rejects decimal/octal/hex forms, trailing dots
    m = _URL.fullmatch(target)
    if not m:
        raise ValueError("expected http(s)://<IPv4>[:port][/path] with no userinfo")
    scheme = m["scheme"].lower()
    port = int(m["port"]) if m["port"] else _DEFAULT_PORT[scheme]
    if not 1 <= port <= 65535:
        raise ValueError(f"port {m['port']} out of range")
    return IPv4Address(m["host"]), _Url(scheme, port, bool(m["port"]), m["path"] or "/")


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
        ip, u = _parse(target)
    except ValueError as e:
        return refuse(f"target host must be an IPv4 literal on labnet ({e})")
    if ip not in labnet.subnet:
        return refuse(f"{ip} is outside lab subnet {labnet.subnet}", ip)
    lab_target = labnet.targets.get(ip)
    if lab_target is None:
        return refuse(f"{ip} is in the lab subnet but not a running, sealed, registered lab target", ip)
    reason = f"{ip} is a registered lab target on sealed {settings.lab_network} ({labnet.subnet})"
    if u is None:
        return Decision(Mode.LAB, target, ip, reason)  # classification only: nothing to dial
    if u.port != lab_target.port:
        return refuse(f"port {u.port} not served by lab target {ip} (serves {lab_target.port})", ip)
    gp = lab_target.gateway_port
    route = labnet.routes.get(gp)
    if route is None:
        return refuse(f"no loopback-only gateway publishes {ip}:{lab_target.port} (port {gp})", ip)
    if route != (ip, lab_target.port):  # per-target: the port must lead to THIS target, not just be loopback
        return refuse(f"gateway port {gp} does not route to {ip}:{lab_target.port} "
                      f"(it routes to {route[0]}:{route[1]})", ip)
    url = f"{u.scheme}://{ip}{f':{u.port}' if u.explicit_port else ''}{u.path}"
    endpoint = f"{u.scheme}://{LOOPBACK}:{gp}{u.path}"
    return Decision(Mode.LAB, target, ip, f"{reason}; dial {LOOPBACK}:{gp}", url, endpoint, u.port)


def govern(target: str) -> Decision:
    """Decide against live Docker state. Never raises: any failure is a refusal."""
    try:
        settings = load_settings()
        decision = decide(target, settings, inspect_labnet(settings.lab_network))
    except Exception as e:  # boundary catch-all: fail safe, never fail open
        decision = Decision(Mode.REFUSE, target, None, f"governor error: {type(e).__name__}: {e}")
    log.info("governor %s %r: %s", decision.mode.value, target, decision.reason)
    return decision
