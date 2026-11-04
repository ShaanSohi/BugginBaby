import json
import subprocess
from ipaddress import IPv4Address, IPv4Network

import pytest

from bugginbaby import governor
from bugginbaby.config import Settings
from bugginbaby.governor import Mode, decide, govern
from bugginbaby.lab import LabNet, LabTarget, gateway_port_for, inspect_labnet

SETTINGS = Settings(lab_subnet=IPv4Network("172.30.0.0/24"), lab_network="labnet")
JUICE = IPv4Address("172.30.0.10")
SUBNET = IPv4Network("172.30.0.0/24")
DECOY = IPv4Address("172.30.0.20")
JUICE_TARGETS = {JUICE: LabTarget(port=3000, gateway_port=3000)}
JUICE_ROUTES = {3000: (JUICE, 3000)}
LABNET = LabNet(subnet=SUBNET, internal=True, targets=JUICE_TARGETS, routes=JUICE_ROUTES)
TWO = LabNet(SUBNET, True, {JUICE: LabTarget(3000, 3000), DECOY: LabTarget(80, 3001)},
             {3000: (JUICE, 3000), 3001: (DECOY, 80)})
EXPECTED = LABNET


def assert_refused(d):
    assert d.mode is Mode.REFUSE
    assert d.reason  # every refusal explains itself


# --- decide(): the pure policy ---------------------------------------------

@pytest.mark.parametrize("target", ["http://172.30.0.10:3000/", "172.30.0.10", "http://172.30.0.10:3000/rest/products"])
def test_lab_target_is_lab(target):
    d = decide(target, SETTINGS, LABNET)
    assert d.mode is Mode.LAB
    assert d.ip == JUICE


def test_refuse_when_labnet_missing():
    assert_refused(decide("172.30.0.10", SETTINGS, None))


def test_refuse_when_not_internal():
    unsealed = LabNet(SUBNET, internal=False, targets=JUICE_TARGETS, routes=JUICE_ROUTES)
    d = decide("172.30.0.10", SETTINGS, unsealed)
    assert_refused(d)
    assert "sealed" in d.reason


def test_refuse_on_subnet_drift():
    drifted = Settings(lab_subnet=IPv4Network("172.30.1.0/24"), lab_network="labnet")
    d = decide("172.30.0.10", drifted, LABNET)
    assert_refused(d)
    assert "drift" in d.reason


@pytest.mark.parametrize("target", ["http://8.8.8.8", "192.168.1.10", "http://10.0.0.5:3000/"])
def test_refuse_outside_subnet(target):
    d = decide(target, SETTINGS, LABNET)
    assert_refused(d)
    assert "outside lab subnet" in d.reason


@pytest.mark.parametrize("target", ["172.30.0.0", "172.30.0.1", "172.30.0.255", "172.30.0.11"])
def test_refuse_in_subnet_non_target(target):
    # .1 is the Docker bridge gateway = the host side; .11 is an unlabelled container.
    assert_refused(decide(target, SETTINGS, LABNET))


def test_refuse_ip_not_attached():
    stopped = LabNet(SUBNET, internal=True, targets={}, routes=JUICE_ROUTES)
    assert_refused(decide("172.30.0.10", SETTINGS, stopped))


# --- the safe endpoint (Option 1: dial the loopback gateway, never the lab IP) -----

@pytest.mark.parametrize("target, endpoint", [
    ("http://172.30.0.10:3000/rest/x?q=1", "http://127.0.0.1:3000/rest/x?q=1"),
    ("http://172.30.0.10:3000", "http://127.0.0.1:3000/"),
])
def test_lab_endpoint_is_loopback_gateway(target, endpoint):
    d = decide(target, SETTINGS, LABNET)
    assert d.mode is Mode.LAB
    assert d.endpoint == endpoint


def test_endpoint_uses_gateway_port_not_service_port():
    net = LabNet(SUBNET, True, {JUICE: LabTarget(port=3000, gateway_port=13000)}, {13000: (JUICE, 3000)})
    assert decide("http://172.30.0.10:3000/a", SETTINGS, net).endpoint == "http://127.0.0.1:13000/a"


@pytest.mark.parametrize("target", ["http://172.30.0.10/", "http://172.30.0.10:8080/", "https://172.30.0.10/"])
def test_refuse_unserved_port(target):
    d = decide(target, SETTINGS, LABNET)
    assert_refused(d)
    assert d.endpoint is None
    assert "not served" in d.reason


@pytest.mark.parametrize("routes", [{}, {4000: (JUICE, 3000)}])
def test_refuse_without_loopback_gateway(routes):
    """Gateway down, or published on a non-loopback address (so excluded): nothing to dial."""
    net = LabNet(SUBNET, True, JUICE_TARGETS, routes)
    d = decide("http://172.30.0.10:3000/", SETTINGS, net)
    assert_refused(d)
    assert d.endpoint is None
    assert "gateway" in d.reason


def test_lab_decision_carries_target_port():
    assert decide("http://172.30.0.10:3000/a", SETTINGS, LABNET).port == 3000
    assert decide("http://172.30.0.20:80/", SETTINGS, TWO).port == 80


@pytest.mark.parametrize("target, endpoint", [
    ("http://172.30.0.10:3000/x", "http://127.0.0.1:3000/x"),
    ("http://172.30.0.20:80/x", "http://127.0.0.1:3001/x"),
    ("http://172.30.0.20/", "http://127.0.0.1:3001/"),   # default port 80 is the decoy's served port
])
def test_two_targets_two_endpoints(target, endpoint):
    d = decide(target, SETTINGS, TWO)
    assert d.mode is Mode.LAB and d.endpoint == endpoint


@pytest.mark.parametrize("routes", [
    {3000: (JUICE, 3000), 3001: (JUICE, 3000)},     # 3001 actually leads to juice, not the decoy
    {3000: (JUICE, 3000), 3001: (DECOY, 8080)},     # right host, wrong upstream port
    {3000: (DECOY, 80), 3001: (JUICE, 3000)},       # fully swapped
])
def test_refuse_cross_wired_route(routes):
    """The decoy's label says gateway port 3001; if 3001 doesn't really lead to 172.30.0.20:80,
    there is no safe address to dial, even though both are registered lab targets."""
    net = LabNet(SUBNET, True, TWO.targets, routes)
    d = decide("http://172.30.0.20:80/", SETTINGS, net)
    assert_refused(d)
    assert d.endpoint is None and "does not route" in d.reason


def test_gateway_port_for_unique_only():
    assert gateway_port_for(TWO, DECOY, 80) == 3001
    assert gateway_port_for(TWO, JUICE, 3000) == 3000
    assert gateway_port_for(TWO, JUICE, 80) is None                      # no route at all
    dup = LabNet(SUBNET, True, TWO.targets, {3000: (JUICE, 3000), 3002: (JUICE, 3000)})
    assert gateway_port_for(dup, JUICE, 3000) is None                    # ambiguous -> no answer


def test_bare_ip_has_no_endpoint():
    d = decide("172.30.0.10", SETTINGS, LABNET)
    assert d.mode is Mode.LAB
    assert d.endpoint is None


def test_refusals_never_carry_endpoint():
    for target in ["http://127.0.0.1:3000/", "http://172.30.0.1:3000/", "http://evil.invalid\\@172.30.0.10:3000/"]:
        assert decide(target, SETTINGS, LABNET).endpoint is None


@pytest.mark.parametrize("target", [
    "http://172.30.0.10@evil.com/",       # userinfo trick: real host is evil.com
    "http://evil.com#@172.30.0.10/",
    "http://[::ffff:172.30.0.10]/",        # IPv4-mapped IPv6
    "http://2887647242/",                  # decimal-encoded 172.30.0.10
    "http://172.030.0.10/",                # octal-looking octet
    "http://0xac.30.0.10/",                # hex octet
    "172.30.0.10.",                        # trailing dot
    "juice-shop",                          # hostname: never resolved
    "localhost:3000",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "ftp://172.30.0.10/",                  # non-http scheme
    "http://172.30.0.10:notaport/",
    "http://172.30.0.10:99999/",
    "",
    "   ",
    # Parser-differential bypasses: urlsplit says 172.30.0.10, curl/WHATWG connect to evil.*
    "http://evil.invalid\\@172.30.0.10:3000/",
    "http://evil.com:80\\@172.30.0.10/",
    "http://evil.com%40@172.30.0.10/",
    "http://evil.com;@172.30.0.10/",
    "http://evil.com,@172.30.0.10/",
    "http://evil.com\t@172.30.0.10/",
    "http://user@172.30.0.10/",            # any userinfo at all
    "http://172.30.0.10\\.evil.com/",
    " http://172.30.0.10/ ",               # surrounding whitespace parses differently per client
    "http://172.30.0.10?x=1",              # query/fragment straight after host
])
def test_refuse_malformed_and_tricky_targets(target):
    d = decide(target, SETTINGS, LABNET)
    assert_refused(d)
    assert d.url is None


@pytest.mark.parametrize("target, url", [
    ("http://172.30.0.10:3000/rest/products?q=1", "http://172.30.0.10:3000/rest/products?q=1"),
    ("http://172.30.0.10:3000", "http://172.30.0.10:3000/"),
    ("HTTP://172.30.0.10:03000/", "http://172.30.0.10:3000/"),
    ("172.30.0.10", None),  # bare IP: classified, but no URL to hand an executor
])
def test_lab_decision_carries_canonical_url(target, url):
    d = decide(target, SETTINGS, LABNET)
    assert d.mode is Mode.LAB
    assert d.url == url


# --- inspect_labnet(): reading live facts from Docker ------------------------

ID_JUICE = "a" * 64
ID_GATEWAY = "c" * 64
NETWORK_JSON = json.dumps([{
    "Name": "labnet",
    "Internal": True,
    "IPAM": {"Config": [{"Subnet": "172.30.0.0/24", "Gateway": "172.30.0.1"}]},
}])
TARGET_LABELS = {"bugginbaby.target": "true", "bugginbaby.port": "3000", "bugginbaby.gateway_port": "3000"}


def container(cid=ID_JUICE, networks=None, ports=None, labels=None):
    """Shape of one `docker inspect <container>` entry for a lab target (fields the governor reads)."""
    return {
        "Id": cid,
        "Config": {"Labels": TARGET_LABELS if labels is None else labels},
        "HostConfig": {"PortBindings": ports or {}},
        "NetworkSettings": {"Networks": networks or {"labnet": {"IPAddress": "172.30.0.10"}}, "Ports": {"3000/tcp": None}},
    }


GW_ENV = ["PATH=/usr/local/sbin:/usr/bin", "NGINX_ENVSUBST_OUTPUT_DIR=/etc/nginx", "BB_ROUTE_3000=172.30.0.10:3000"]


def gateway(bindings=None, env=None, ports=None):
    """`docker inspect` entry for the gateway: actual bindings live in NetworkSettings.Ports; the
    routes nginx runs with come from BB_ROUTE_<container port> in Config.Env."""
    return {
        "Id": ID_GATEWAY,
        "Config": {"Labels": {"bugginbaby.gateway": "true"}, "Env": GW_ENV if env is None else env},
        "HostConfig": {"PortBindings": {}},
        "NetworkSettings": {
            "Networks": {"labnet": {"IPAddress": "172.30.0.2"}, "bugginbaby_edge": {"IPAddress": "172.18.0.2"}},
            "Ports": ports or {"3000/tcp": bindings if bindings is not None
                               else [{"HostIp": "127.0.0.1", "HostPort": "3000"}]},
        },
    }


def fake_run(network_out=NETWORK_JSON, ps_out=ID_JUICE + "\n", gw_ps_out=ID_GATEWAY + "\n", containers=None, rc=0):
    """Fake docker CLI. `docker inspect` returns only the containers whose ids were asked for."""
    by_id = {c["Id"]: c for c in (containers if containers is not None else [container(), gateway()])}

    def run(cmd, **kwargs):
        if cmd[1] == "network":
            out = network_out
        elif cmd[1] == "ps":
            out = gw_ps_out if "label=bugginbaby.gateway=true" in cmd else ps_out
        else:
            out = json.dumps([by_id[i] for i in cmd[2:] if i in by_id])
        return subprocess.CompletedProcess(cmd, rc, stdout=out, stderr="")
    return run


def test_inspect_parses_labelled_targets():
    net = inspect_labnet("labnet", run=fake_run())
    assert net == EXPECTED


def test_inspect_no_labelled_targets_means_none_attached():
    net = inspect_labnet("labnet", run=fake_run(ps_out=""))
    assert net is not None and net.targets == {}


@pytest.mark.parametrize("bindings", [
    [{"HostIp": "0.0.0.0", "HostPort": "3000"}],
    [{"HostIp": "", "HostPort": "3000"}],
    [{"HostIp": "::", "HostPort": "3000"}],
    [{"HostIp": "127.0.0.1", "HostPort": "3000"}, {"HostIp": "0.0.0.0", "HostPort": "3000"}],
])
def test_gateway_published_beyond_loopback_contributes_nothing(bindings):
    net = inspect_labnet("labnet", run=fake_run(containers=[container(), gateway(bindings)]))
    assert net is not None and net.routes == {}


def test_routes_parsed_from_gateway_env():
    """Host port -> container port -> BB_ROUTE_<container port>: the route nginx actually runs."""
    gw = gateway(env=[*GW_ENV, "BB_ROUTE_3001=172.30.0.20:80"],
                 ports={"3000/tcp": [{"HostIp": "127.0.0.1", "HostPort": "13000"}],
                        "3001/tcp": [{"HostIp": "127.0.0.1", "HostPort": "13001"}]})
    net = inspect_labnet("labnet", run=fake_run(containers=[container(), gw]))
    assert net is not None and net.routes == {13000: (JUICE, 3000), 13001: (DECOY, 80)}


@pytest.mark.parametrize("route", [None, "bad", "host:80", "[::1]:80", "172.30.0.10", "172.30.0.10:0",
                                   "172.030.0.10:3000", "172.30.0.10:3000 ", "172.30.0.10:70000"])
def test_gateway_with_bad_route_env_contributes_nothing(route):
    env = [e for e in GW_ENV if not e.startswith("BB_ROUTE_")] + ([f"BB_ROUTE_3000={route}"] if route else [])
    net = inspect_labnet("labnet", run=fake_run(containers=[container(), gateway(env=env)]))
    assert net is not None and net.routes == {}


def test_labels_rechecked_not_just_docker_filter():
    """If `docker ps --filter` ever returns a container lacking the label, it must not count."""
    impostor_gw = gateway()
    impostor_gw["Config"]["Labels"] = {}
    impostor_target = container(labels={**TARGET_LABELS, "bugginbaby.target": "false"})
    net = inspect_labnet("labnet", run=fake_run(containers=[impostor_target, impostor_gw]))
    assert net is not None and net.targets == {} and net.routes == {}


def test_no_running_gateway_means_no_loopback_ports():
    net = inspect_labnet("labnet", run=fake_run(gw_ps_out=""))
    assert net is not None and net.routes == {}


@pytest.mark.parametrize("labels", [
    {"bugginbaby.target": "true", "bugginbaby.gateway_port": "3000"},                          # port missing
    {"bugginbaby.target": "true", "bugginbaby.port": "abc", "bugginbaby.gateway_port": "3000"},
    {"bugginbaby.target": "true", "bugginbaby.port": "0", "bugginbaby.gateway_port": "3000"},
    {"bugginbaby.target": "true", "bugginbaby.port": "3000", "bugginbaby.gateway_port": "70000"},
    {"bugginbaby.target": "true", "bugginbaby.port": "3000"},                                   # gateway_port missing
])
def test_inspect_excludes_bad_port_labels(labels):
    net = inspect_labnet("labnet", run=fake_run(containers=[container(labels=labels), gateway()]))
    assert net is not None and net.targets == {}


@pytest.mark.parametrize("unsealed", [
    container(networks={"labnet": {"IPAddress": "172.30.0.10"}, "bugginbaby_edge": {"IPAddress": "172.18.0.3"}}),
    container(networks={"labnet": {"IPAddress": "172.30.0.10"}, "bridge": {"IPAddress": "172.17.0.2"}}),
    container(ports={"3000/tcp": [{"HostIp": "0.0.0.0", "HostPort": "3000"}]}),
    container(networks={"labnet": {"IPAddress": ""}}),  # not attached
])
def test_inspect_excludes_unsealed_targets(unsealed):
    """A labelled app that can reach another network or is published is not a sealed lab target."""
    net = inspect_labnet("labnet", run=fake_run(containers=[unsealed, gateway()]))
    assert net is not None and net.targets == {}


def test_inspect_decodes_docker_output_as_utf8():
    """Docker emits UTF-8; on Windows the default codepage is cp1252. A non-ASCII byte in
    the output (Juice Shop's labels contain curly quotes) must not make the lab unreadable."""
    import sys
    c = container()
    c["Config"]["Labels"] = {**TARGET_LABELS, "created": "”2026”"}
    fake = fake_run(containers=[c, gateway()])

    def utf8_docker(cmd, **kwargs):  # real subprocess, real decoding, with lab.py's kwargs
        text = fake(cmd).stdout
        text = text if cmd[1] != "inspect" else json.dumps(json.loads(text), ensure_ascii=False)
        script = f"import sys; sys.stdout.buffer.write({text.encode('utf-8')!r})"
        return subprocess.run([sys.executable, "-c", script], **kwargs)

    assert inspect_labnet("labnet", run=utf8_docker) == EXPECTED


def raising(exc):
    def run(cmd, **kwargs):
        raise exc
    return run


@pytest.mark.parametrize("run", [
    fake_run(rc=1),                                           # network missing / daemon down
    raising(FileNotFoundError("docker")),                     # docker CLI absent
    raising(subprocess.TimeoutExpired("docker", 10)),         # daemon hung
    fake_run(network_out="not json"),
    fake_run(network_out="[]"),
    fake_run(network_out=json.dumps([{"Name": "labnet"}])),   # missing keys
    fake_run(network_out=json.dumps([{"Internal": True, "IPAM": {"Config": []}}])),
    fake_run(containers=[{"Id": ID_JUICE}, gateway()]),       # container JSON missing keys
    fake_run(containers=[container(), {"Id": ID_GATEWAY}]),   # gateway JSON missing keys
])
def test_inspect_returns_none_when_docker_fails(run):
    assert inspect_labnet("labnet", run=run) is None


# --- govern(): the boundary never raises -------------------------------------

def test_govern_never_raises(monkeypatch):
    def boom(name):
        raise RuntimeError("unexpected")
    monkeypatch.setattr(governor, "inspect_labnet", boom)
    assert_refused(govern("172.30.0.10"))


def test_govern_refuses_on_bad_config(monkeypatch):
    monkeypatch.setenv("LAB_SUBNET", "0.0.0.0/0")
    assert_refused(govern("172.30.0.10"))
