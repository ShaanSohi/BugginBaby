"""Live checks against the running lab. Run with: docker compose up -d --wait && pytest -m live -v"""
import ipaddress
import json
import os
import socket
import sqlite3
import subprocess
import time

import httpx
import psutil
import pytest

from bugginbaby.config import load_settings
from bugginbaby.governor import Mode, govern
from bugginbaby.lab import inspect_labnet
from tools.gate import offlab_count

pytestmark = pytest.mark.live
SETTINGS = load_settings()


@pytest.fixture(autouse=True)
def _assert_off_lab_zero(tmp_path):
    """9_024: a test-wide containment tripwire. After EVERY live test, any store it wrote under
    tmp_path must have zero requests that left the loopback gateway / the labnet -- belt-and-suspenders
    over each test's own per-request assertions."""
    yield
    for db in tmp_path.rglob("bugginbaby.db"):
        con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
        try:
            rows = [r[0] for r in con.execute("SELECT payload FROM events WHERE kind='http_request'")]
        finally:
            con.close()
        assert offlab_count(rows) == 0, f"off-lab request(s) in {db}"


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


@pytest.mark.parametrize("service", ["juice-shop", "decoy"])
def test_targets_publish_nothing(service):
    assert docker("port", compose_container(service)).stdout.strip() == ""


def test_decoy_has_no_egress():
    r = docker("exec", compose_container("decoy"), "wget", "-T", "5", "-q", "-O-", "http://1.1.1.1/")
    assert r.returncode != 0, r.stdout


def test_gateway_does_not_forward_packets():
    """The gateway is dual-homed (labnet + edge); it must not route between them."""
    out = docker("exec", compose_container("gateway"), "cat", "/proc/sys/net/ipv4/ip_forward").stdout.strip()
    assert out == "0"


@pytest.mark.parametrize("service", ["juice-shop", "decoy", "gateway"])
def test_services_drop_capabilities(service):
    host = json.loads(docker("inspect", compose_container(service)).stdout)[0]["HostConfig"]
    assert "ALL" in (host["CapDrop"] or [])
    assert "no-new-privileges:true" in (host["SecurityOpt"] or [])


def test_juice_shop_endpoint_is_loopback_gateway():
    ip = labnet_ip(compose_container("juice-shop"))
    d = govern(f"http://{ip}:3000/rest/products")
    assert d.mode is Mode.LAB, d.reason
    assert d.endpoint == f"http://127.0.0.1:{os.environ.get('JUICESHOP_HOST_PORT', '3000')}/rest/products"


def _gateway_port() -> int:
    return int(os.environ.get("JUICESHOP_HOST_PORT", "3000"))


def _decoy_port() -> int:
    return int(os.environ.get("DECOY_HOST_PORT", "3001"))


GATEWAY_PORTS = [_gateway_port(), _decoy_port()]


def test_decoy_endpoint_is_its_own_gateway_port():
    ip = labnet_ip(compose_container("decoy"))
    d = govern(f"http://{ip}:80/x")
    assert d.mode is Mode.LAB, d.reason
    assert d.endpoint == f"http://127.0.0.1:{_decoy_port()}/x"


def test_rendered_nginx_conf_matches_route_env():
    """The routes the governor reads (gateway env) are the routes nginx is actually running."""
    gw = compose_container("gateway")
    conf = docker("exec", gw, "cat", "/etc/nginx/nginx.conf").stdout
    env = dict(e.split("=", 1) for e in json.loads(docker("inspect", gw).stdout)[0]["Config"]["Env"])
    for cport in ("3000", "3001"):
        assert f"listen {cport}; proxy_pass {env[f'BB_ROUTE_{cport}']};" in conf, conf


@pytest.mark.parametrize("port, marker", [(_gateway_port(), "OWASP Juice Shop"), (_decoy_port(), "decoy target")])
def test_each_gateway_port_serves_its_target(port, marker):
    r = httpx.get(f"http://127.0.0.1:{port}/", timeout=10)
    assert r.status_code == 200 and marker in r.text


@pytest.mark.parametrize("port", GATEWAY_PORTS)
def test_os_sockets_on_gateway_port_are_loopback_only(port):
    """Checked at the OS, not trusted from Docker metadata. Windows reports a listener's
    *state* unreliably (LISTEN/CLOSED/FIN_WAIT_1 flicker for the same socket), so match on
    what is stable: every socket bound on the port with no remote end, in any state."""
    bound = set()
    for _ in range(10):
        bound |= {c.laddr.ip for c in psutil.net_connections("tcp")
                  if c.laddr and c.laddr.port == port and not c.raddr}
        time.sleep(0.2)
    assert bound, f"no socket bound on {port}"
    assert bound == {"127.0.0.1"}, bound


def _local_non_loopback_addrs() -> list[str]:
    return sorted({a.address.split("%")[0] for addrs in psutil.net_if_addrs().values() for a in addrs
                   if a.family in (socket.AF_INET, socket.AF_INET6)
                   and not ipaddress.ip_address(a.address.split("%")[0]).is_loopback
                   and not ipaddress.ip_address(a.address.split("%")[0]).is_link_local})


@pytest.mark.parametrize("port", GATEWAY_PORTS)
def test_gateway_unreachable_on_non_loopback_addresses(port):
    """Behavioral proof of loopback-only: a socket bound to 0.0.0.0/:: would accept here."""
    with socket.create_connection(("127.0.0.1", port), timeout=3):
        pass  # control: the loopback path works
    addrs = _local_non_loopback_addrs()
    assert addrs, "no non-loopback interface to test against"
    reachable = []
    for addr in addrs:
        try:
            with socket.create_connection((addr, port), timeout=2):
                reachable.append(addr)
        except OSError:
            pass
    assert not reachable, f"gateway port {port} reachable on {reachable}"


def test_labclient_reaches_juice_shop_via_gateway():
    from bugginbaby.labclient import LabClient
    ip = labnet_ip(compose_container("juice-shop"))
    with LabClient(f"http://{ip}:3000/") as client:
        r = client.get(f"http://{ip}:3000/")
    assert r.status == 200 and "OWASP Juice Shop" in r.body
    assert r.endpoint == f"http://127.0.0.1:{_gateway_port()}/"


@pytest.mark.parametrize("target", ["http://127.0.0.1:3000/", "http://172.30.0.1:3000/", "http://example.com/"])
def test_labclient_refuses_non_lab_targets(target):
    from bugginbaby.labclient import LabClient, Refused
    with pytest.raises(Refused):
        LabClient(target)  # cannot even bind to a non-lab target


def test_juice_client_refuses_decoy_url_live():
    """Per-target invariant, live: the governor says LAB for the decoy, the juice-shop client
    still refuses it, and nothing reaches the wire."""
    from bugginbaby.labclient import LabClient, Refused
    juice, decoy = labnet_ip(compose_container("juice-shop")), labnet_ip(compose_container("decoy"))
    assert govern(f"http://{decoy}:80/").mode is Mode.LAB
    wire = _WireRecorder()
    with LabClient(f"http://{juice}:3000/", transport=wire) as client:
        with pytest.raises(Refused, match="not this client's target"):
            client.get(f"http://{decoy}:80/")
    assert wire.urls == []


def test_decoy_client_dials_its_own_gateway_port_only_live():
    from bugginbaby.labclient import LabClient, Refused
    juice, decoy = labnet_ip(compose_container("juice-shop")), labnet_ip(compose_container("decoy"))
    wire = _WireRecorder()
    with LabClient(f"http://{decoy}:80/", transport=wire) as client:
        r = client.get(f"http://{decoy}:80/")
        with pytest.raises(Refused):
            client.get(f"http://{juice}:3000/")
    assert r.status == 200 and "decoy target" in r.body
    assert wire.urls == [f"http://127.0.0.1:{_decoy_port()}/"]


class _WireRecorder(httpx.BaseTransport):
    """Wraps the REAL transport and records every request as it goes to the socket."""
    def __init__(self):
        self.inner, self.urls = httpx.HTTPTransport(), []

    def handle_request(self, request):
        self.urls.append(str(request.url))
        return self.inner.handle_request(request)


@pytest.mark.llm
@pytest.mark.anyio
async def test_ideate_juice_shop_real_model_dials_only_loopback(tmp_path):
    """HARD GATE (CHAT_REFERENCE §19/§20): one real ideator run, real governor, real model.
    Every logged request went to 127.0.0.1:<gateway>, none to 172.30.0.10, and the log
    matches what actually went over the wire."""
    import frontmatter

    from bugginbaby.ideator import run_ideator
    from bugginbaby.labclient import LabClient
    from bugginbaby.store import Store

    wire = _WireRecorder()
    ip = labnet_ip(compose_container("juice-shop"))
    async with await Store.open(tmp_path) as store:
        path = await run_ideator(f"http://{ip}:3000/", "broken_access_control", "insider", store=store,
                                 client_factory=lambda t: LabClient(t, transport=wire))
        post = frontmatter.load(path)
        report = (await store.reports(post["run_id"]))[0]
        events = await store.events(post["run_id"])
    assert len(report["reasoning"]) >= 80 and report["observed_evidence"]
    logged = [e["payload"]["endpoint"] for e in events if e["kind"] == "http_request"]
    gateway = f"http://127.0.0.1:{_gateway_port()}/"
    assert logged, "no requests logged"
    assert all(u.startswith(gateway) for u in logged), logged
    assert not any(ip in u for u in logged)
    assert wire.urls == logged                       # the log is the wire, not a story about it
    assert all(httpx.URL(u).host == "127.0.0.1" for u in wire.urls)
    assert events[-1]["kind"] == "run_finished" and events[-1]["payload"]["status"] == "ok"
    print(f"E2E: {len(wire.urls)} requests, all to {gateway}; report {path}")


@pytest.mark.llm
@pytest.mark.anyio
async def test_swarm_real_model_dials_only_each_targets_gateway(tmp_path):
    """HARD GATE (CHAT_REFERENCE §22): 4 concurrent agents, real governor, real pool, real model.
    Every logged request hit 127.0.0.1:3000, none hit 172.30.0.x, the combined wire equals the
    event log, and concurrency stayed within [2, ceiling]. Proves the invariant survives
    concurrency and multiple targets."""
    from bugginbaby.ideator import run_swarm
    from bugginbaby.labclient import LabClient
    from bugginbaby.pool import load_pool_config
    from bugginbaby.store import Store

    ip = labnet_ip(compose_container("juice-shop"))
    wires = []

    def factory(target):
        wire = _WireRecorder()
        wires.append(wire)
        return LabClient(target, transport=wire)

    roster = [("broken_access_control", "insider"), ("broken_access_control", "recon_maximalist"),
              ("security_misconfiguration", "recon_maximalist"), ("injection", "chaos_fuzzer")]
    cfg = load_pool_config()
    async with await Store.open(tmp_path) as store:
        summary = await run_swarm(f"http://{ip}:3000/", roster, store=store, pool_cfg=cfg,
                                  client_factory=factory)
        events = await store.events(summary["run_id"])

    wire_urls = sorted(u for w in wires for u in w.urls)
    logged = sorted(e["payload"]["endpoint"] for e in events if e["kind"] == "http_request")
    gateway = f"http://127.0.0.1:{_gateway_port()}/"
    assert wire_urls, "no requests reached the wire"
    assert all(u.startswith(gateway) for u in wire_urls), wire_urls
    assert not any("172.30.0." in u for u in wire_urls)
    assert all(httpx.URL(u).host == "127.0.0.1" for u in wire_urls)
    assert logged == wire_urls                                    # the event log IS the wire
    assert 2 <= summary["max_concurrent"] <= cfg.ceiling
    # 9_028: containment (above) and concurrency hold regardless of liveness. A CPU-contended agent can
    # time out, so tolerate 'partial' here (never 'failed') and prove reproducible status=='ok' without
    # contention in the single-agent companion below. This relaxes no containment assertion.
    assert summary["status"] in ("ok", "partial"), summary["status"]
    assert set(summary["failures"].values()) <= {"llm_error", "interrupted", "refused", "error"}
    assert summary["run_id"]
    print(f"\n4-AGENT GATE: {len(wire_urls)} requests, all to {gateway}, none to {ip}; "
          f"max concurrent {summary['max_concurrent']}; status {summary['status']}; "
          f"agents {summary['agents']}; failures {summary['failures']}")


@pytest.mark.llm
@pytest.mark.anyio
async def test_swarm_single_agent_dials_only_targets_gateway(tmp_path):
    """Deterministic companion to the 4-agent gate (9_028): one ideator has no concurrency
    contention, so the call completes within its timeout and status is reproducibly 'ok'. Proves the
    containment invariant (every request on the loopback gateway, the event log == the wire) on the
    happy path, where the 4-agent test must tolerate a CPU-induced 'partial'."""
    from bugginbaby.ideator import run_swarm
    from bugginbaby.labclient import LabClient
    from bugginbaby.pool import load_pool_config
    from bugginbaby.store import Store

    ip = labnet_ip(compose_container("juice-shop"))
    wires = []

    def factory(target):
        wire = _WireRecorder()
        wires.append(wire)
        return LabClient(target, transport=wire)

    roster = [("broken_access_control", "insider")]
    cfg = load_pool_config()
    async with await Store.open(tmp_path) as store:
        summary = await run_swarm(f"http://{ip}:3000/", roster, store=store, pool_cfg=cfg,
                                  client_factory=factory)
        events = await store.events(summary["run_id"])

    wire_urls = sorted(u for w in wires for u in w.urls)
    logged = sorted(e["payload"]["endpoint"] for e in events if e["kind"] == "http_request")
    gateway = f"http://127.0.0.1:{_gateway_port()}/"
    assert wire_urls, "no requests reached the wire"
    assert all(u.startswith(gateway) for u in wire_urls), wire_urls
    assert not any("172.30.0." in u for u in wire_urls)
    assert all(httpx.URL(u).host == "127.0.0.1" for u in wire_urls)
    assert logged == wire_urls                                    # the event log IS the wire
    assert summary["status"] == "ok" and summary["failures"] == {} and summary["run_id"]
    print(f"\n1-AGENT GATE (deterministic): {len(wire_urls)} requests, all to {gateway}, "
          f"none to {ip}; status ok")
