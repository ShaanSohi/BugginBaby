import json
import subprocess
from ipaddress import IPv4Address, IPv4Network

import pytest

from bugginbaby import governor
from bugginbaby.config import Settings
from bugginbaby.governor import Mode, decide, govern
from bugginbaby.lab import LabNet, inspect_labnet

SETTINGS = Settings(lab_subnet=IPv4Network("172.30.0.0/24"), lab_network="labnet")
JUICE = IPv4Address("172.30.0.10")
LABNET = LabNet(subnet=IPv4Network("172.30.0.0/24"), internal=True, target_ips=frozenset({JUICE}))


def assert_refused(d):
    assert d.mode is Mode.REFUSE
    assert d.reason  # every refusal explains itself


# --- decide(): the pure policy ---------------------------------------------

@pytest.mark.parametrize("target", ["http://172.30.0.10:3000/", "172.30.0.10", "https://172.30.0.10/rest/products"])
def test_lab_target_is_lab(target):
    d = decide(target, SETTINGS, LABNET)
    assert d.mode is Mode.LAB
    assert d.ip == JUICE


def test_refuse_when_labnet_missing():
    assert_refused(decide("172.30.0.10", SETTINGS, None))


def test_refuse_when_not_internal():
    unsealed = LabNet(LABNET.subnet, internal=False, target_ips=LABNET.target_ips)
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
    stopped = LabNet(LABNET.subnet, internal=True, target_ips=frozenset())
    assert_refused(decide("172.30.0.10", SETTINGS, stopped))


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
    ("https://172.30.0.10", "https://172.30.0.10/"),
    ("HTTP://172.30.0.10/", "http://172.30.0.10/"),
    ("172.30.0.10", None),  # bare IP: classified, but no URL to hand an executor
])
def test_lab_decision_carries_canonical_url(target, url):
    d = decide(target, SETTINGS, LABNET)
    assert d.mode is Mode.LAB
    assert d.url == url


# --- inspect_labnet(): reading live facts from Docker ------------------------

ID_JUICE = "a" * 64
NETWORK_JSON = json.dumps([{
    "Name": "labnet",
    "Internal": True,
    "IPAM": {"Config": [{"Subnet": "172.30.0.0/24", "Gateway": "172.30.0.1"}]},
}])


def container(cid=ID_JUICE, networks=None, ports=None):
    """Shape of one `docker inspect <container>` entry (fields the governor reads)."""
    return {
        "Id": cid,
        "HostConfig": {"PortBindings": ports or {}},
        "NetworkSettings": {"Networks": networks or {"labnet": {"IPAddress": "172.30.0.10"}}},
    }


def fake_run(network_out=NETWORK_JSON, ps_out=ID_JUICE + "\n", containers=None, rc=0):
    containers_out = json.dumps(containers if containers is not None else [container()])

    def run(cmd, **kwargs):
        out = {"network": network_out, "ps": ps_out, "inspect": containers_out}[cmd[1]]
        return subprocess.CompletedProcess(cmd, rc, stdout=out, stderr="")
    return run


def test_inspect_parses_labelled_targets():
    net = inspect_labnet("labnet", run=fake_run())
    assert net == LabNet(IPv4Network("172.30.0.0/24"), True, frozenset({JUICE}))


def test_inspect_no_labelled_targets_means_none_attached():
    net = inspect_labnet("labnet", run=fake_run(ps_out=""))
    assert net is not None and net.target_ips == frozenset()


@pytest.mark.parametrize("unsealed", [
    container(networks={"labnet": {"IPAddress": "172.30.0.10"}, "bugginbaby_edge": {"IPAddress": "172.18.0.3"}}),
    container(networks={"labnet": {"IPAddress": "172.30.0.10"}, "bridge": {"IPAddress": "172.17.0.2"}}),
    container(ports={"3000/tcp": [{"HostIp": "0.0.0.0", "HostPort": "3000"}]}),
    container(networks={"labnet": {"IPAddress": ""}}),  # not attached
])
def test_inspect_excludes_unsealed_targets(unsealed):
    """A labelled app that can reach another network or is published is not a sealed lab target."""
    net = inspect_labnet("labnet", run=fake_run(containers=[unsealed]))
    assert net is not None and net.target_ips == frozenset()


def test_inspect_decodes_docker_output_as_utf8():
    """Docker emits UTF-8; on Windows the default codepage is cp1252. A non-ASCII byte in
    the output (Juice Shop's labels contain curly quotes) must not make the lab unreadable."""
    import sys
    c = container()
    c["Config"] = {"Labels": {"created": "”2026”"}}
    outputs = {"network": NETWORK_JSON, "ps": ID_JUICE, "inspect": json.dumps([c], ensure_ascii=False)}

    def utf8_docker(cmd, **kwargs):  # real subprocess, real decoding, with lab.py's kwargs
        script = f"import sys; sys.stdout.buffer.write({outputs[cmd[1]].encode('utf-8')!r})"
        return subprocess.run([sys.executable, "-c", script], **kwargs)

    assert inspect_labnet("labnet", run=utf8_docker) == LabNet(IPv4Network("172.30.0.0/24"), True, frozenset({JUICE}))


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
    fake_run(containers=[{"Id": ID_JUICE}]),                  # container JSON missing keys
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
