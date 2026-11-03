"""Live facts about the lab network, read from Docker (the authority on what is actually running)."""
import json
import subprocess
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Network

TARGET_LABEL = "bugginbaby.target=true"  # set on vulnerable apps only, never on lab infrastructure


@dataclass(frozen=True)
class LabNet:
    subnet: IPv4Network
    internal: bool
    target_ips: frozenset[IPv4Address]


def _docker(run, *args: str) -> str:
    # Docker emits UTF-8; don't let the host codepage (cp1252 on Windows) decode it.
    result = run(["docker", *args], capture_output=True, encoding="utf-8", timeout=10)
    if result.returncode != 0:
        raise OSError(result.stderr.strip() or f"docker {args[0]} failed")
    return result.stdout


def _sealed_ip(container: dict, network: str) -> IPv4Address | None:
    """A target's labnet IP, only if labnet is its ONLY network and it publishes no ports."""
    networks = container["NetworkSettings"]["Networks"]
    if set(networks) != {network} or container["HostConfig"]["PortBindings"]:
        return None
    ip = networks[network]["IPAddress"]
    return IPv4Address(ip) if ip else None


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
        ids = _docker(run, "ps", "-q", "--no-trunc", "--filter", f"label={TARGET_LABEL}").split()
        containers = json.loads(_docker(run, "inspect", *ids)) if ids else []
        ips = frozenset(ip for c in containers if (ip := _sealed_ip(c, name)))
        return LabNet(subnet=v4[0], internal=net["Internal"], target_ips=ips)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        return None
