"""Live facts about the lab network, read from Docker (the authority on what is actually running)."""
import json
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Network

TARGET_LABEL = "bugginbaby.target"    # set on vulnerable apps only, never on lab infrastructure
GATEWAY_LABEL = "bugginbaby.gateway"  # set on the loopback gateway only
LOOPBACK = "127.0.0.1"


@dataclass(frozen=True)
class LabTarget:
    port: int          # service port on labnet
    gateway_port: int  # loopback port the gateway publishes for this target


@dataclass(frozen=True)
class LabNet:
    subnet: IPv4Network
    internal: bool
    targets: Mapping[IPv4Address, LabTarget]
    # host gateway port -> the (ip, port) nginx actually forwards it to; only gateways whose
    # bindings are ALL 127.0.0.1 and whose every route is well-formed contribute
    routes: Mapping[int, tuple[IPv4Address, int]]


def _docker(run, *args: str) -> str:
    # Docker emits UTF-8; don't let the host codepage (cp1252 on Windows) decode it.
    result = run(["docker", *args], capture_output=True, encoding="utf-8", timeout=10)
    if result.returncode != 0:
        raise OSError(result.stderr.strip() or f"docker {args[0]} failed")
    return result.stdout


def _port(value) -> int:
    if not (isinstance(value, str) and value.isascii() and value.isdigit() and 1 <= int(value) <= 65535):
        raise ValueError(f"bad port {value!r}")
    return int(value)


def _sealed_target(container: dict, network: str) -> tuple[IPv4Address, LabTarget] | None:
    """A target only if: labelled, labnet is its ONLY network, it publishes nothing, ports labelled."""
    labels = container["Config"]["Labels"] or {}
    networks = container["NetworkSettings"]["Networks"]
    if labels.get(TARGET_LABEL) != "true" or set(networks) != {network} or container["HostConfig"]["PortBindings"]:
        return None
    ip = networks[network]["IPAddress"]
    try:
        target = LabTarget(_port(labels.get("bugginbaby.port")), _port(labels.get("bugginbaby.gateway_port")))
    except ValueError:
        return None
    return (IPv4Address(ip), target) if ip else None


def _route(value: str | None) -> tuple[IPv4Address, int]:
    ip, sep, port = (value or "").rpartition(":")
    if not sep:
        raise ValueError(f"bad route {value!r}")
    return IPv4Address(ip), _port(port)  # strict: no names, no IPv6, no leading zeros, no spaces


def _gateway_routes(container: dict) -> dict[int, tuple[IPv4Address, int]]:
    """Routes a gateway actually serves: host port -> container port -> BB_ROUTE_<container port>
    (the env nginx renders its config from). All or nothing: any binding beyond loopback, or any
    missing/malformed route, and this gateway contributes no routes at all."""
    if (container["Config"]["Labels"] or {}).get(GATEWAY_LABEL) != "true":
        return {}
    env = dict(e.split("=", 1) for e in (container["Config"].get("Env") or []) if "=" in e)
    routes = {}
    try:
        for key, bindings in (container["NetworkSettings"]["Ports"] or {}).items():
            for b in bindings or []:
                cport, proto = key.split("/")
                if b["HostIp"] != LOOPBACK or proto != "tcp":
                    return {}
                routes[_port(b["HostPort"])] = _route(env.get(f"BB_ROUTE_{_port(cport)}"))
    except ValueError:
        return {}
    return routes


def gateway_port_for(labnet: LabNet, ip: IPv4Address, port: int) -> int | None:
    """The unique loopback gateway port that routes to (ip, port); None if there is none or several."""
    matches = [p for p, route in labnet.routes.items() if route == (ip, port)]
    return matches[0] if len(matches) == 1 else None


def _inspect_labelled(run, label: str) -> list[dict]:
    ids = _docker(run, "ps", "-q", "--no-trunc", "--filter", f"label={label}=true").split()
    return json.loads(_docker(run, "inspect", *ids)) if ids else []


def inspect_labnet(name: str, run=subprocess.run) -> LabNet | None:
    """Return the lab network's facts, or None if anything about it can't be established."""
    try:
        nets = json.loads(_docker(run, "network", "inspect", name))
        if len(nets) != 1 or nets[0]["Name"] != name:  # `inspect` also matches ID prefixes
            return None
        net = nets[0]
        v4 = [IPv4Network(c["Subnet"]) for c in net["IPAM"]["Config"] if ":" not in c["Subnet"]]
        if len(v4) != 1 or not isinstance(net["Internal"], bool):
            return None
        targets = dict(t for c in _inspect_labelled(run, TARGET_LABEL) if (t := _sealed_target(c, name)))
        routes = {}
        for c in _inspect_labelled(run, GATEWAY_LABEL):
            for p, route in _gateway_routes(c).items():
                routes[p] = route if routes.get(p, route) == route else None  # conflicting claims -> none
        routes = {p: r for p, r in routes.items() if r is not None}
        return LabNet(subnet=v4[0], internal=net["Internal"], targets=targets, routes=routes)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        return None
