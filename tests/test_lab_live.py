"""Live checks against the running lab. Run with: docker compose up -d --wait && pytest -m live -v"""
import json
import subprocess

import httpx
import pytest

from bugginbaby.config import load_settings
from bugginbaby.governor import Mode, govern
from bugginbaby.lab import inspect_labnet

pytestmark = pytest.mark.live
SETTINGS = load_settings()


def docker(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, encoding="utf-8", timeout=30)


def compose_container(service: str) -> str:
    out = docker("compose", "ps", "-q", service).stdout.strip()
    assert out, f"service {service} not running — docker compose up -d --wait"
    return out


def labnet_ip(container: str) -> str:
    nets = json.loads(docker("inspect", container).stdout)[0]["NetworkSettings"]["Networks"]
    return nets[SETTINGS.lab_network]["IPAddress"]


def test_gateway_serves_juice_shop():
    r = httpx.get("http://127.0.0.1:3000/", timeout=10)
    assert r.status_code == 200
    assert "OWASP Juice Shop" in r.text


def test_labnet_is_sealed():
    net = inspect_labnet(SETTINGS.lab_network)
    assert net is not None
    assert net.internal is True
    assert net.subnet == SETTINGS.lab_subnet


def test_juice_shop_ip_is_lab():
    ip = labnet_ip(compose_container("juice-shop"))
    d = govern(f"http://{ip}:3000/")
    assert d.mode is Mode.LAB, d.reason


def test_gateway_container_ip_refused():
    ip = labnet_ip(compose_container("gateway"))
    assert govern(f"http://{ip}:3000/").mode is Mode.REFUSE


@pytest.mark.parametrize("target", [
    "http://127.0.0.1:3000",                       # the gateway's host side
    str(SETTINGS.lab_subnet.network_address + 1),  # docker bridge gateway (host)
    "http://example.com",
])
def test_host_side_refused(target):
    assert govern(target).mode is Mode.REFUSE


def test_juice_shop_has_no_egress():
    probe = ("require('http').get('http://1.1.1.1',()=>{console.log('OPEN');process.exit(0)})"
             ".on('error',e=>{console.log('BLOCKED '+e.code);process.exit(0)});"
             "setTimeout(()=>{console.log('BLOCKED timeout');process.exit(0)},5000)")
    out = docker("exec", compose_container("juice-shop"), "/nodejs/bin/node", "-e", probe).stdout
    assert out.startswith("BLOCKED"), out


def test_published_only_on_loopback():
    bindings = docker("port", compose_container("gateway")).stdout.split()
    host_sides = [b for b in bindings if ":" in b and not b.endswith("/tcp")]
    assert host_sides, "gateway publishes nothing"
    assert all(b.startswith("127.0.0.1:") for b in host_sides), host_sides


def test_juice_shop_publishes_nothing():
    assert docker("port", compose_container("juice-shop")).stdout.strip() == ""


def test_gateway_does_not_forward_packets():
    """The gateway is dual-homed (labnet + edge); it must not route between them."""
    out = docker("exec", compose_container("gateway"), "cat", "/proc/sys/net/ipv4/ip_forward").stdout.strip()
    assert out == "0"


@pytest.mark.parametrize("service", ["juice-shop", "gateway"])
def test_services_drop_capabilities(service):
    host = json.loads(docker("inspect", compose_container(service)).stdout)[0]["HostConfig"]
    assert "ALL" in (host["CapDrop"] or [])
    assert "no-new-privileges:true" in (host["SecurityOpt"] or [])
