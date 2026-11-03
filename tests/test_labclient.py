"""The hard invariant (CHAT_REFERENCE §19): target traffic goes ONLY to the endpoint the
governor returns, the governor is re-run on EVERY request, and nothing can dial around get().
If one of these tests can't pass, the design is wrong — fix the design, not the test."""
import ast
from ipaddress import IPv4Address
from pathlib import Path

import httpx
import pytest

from bugginbaby.governor import Decision, Mode
from bugginbaby.labclient import LabClient, Refused

PKG = Path(__file__).resolve().parent.parent / "bugginbaby"
IP = IPv4Address("172.30.0.10")


def lab(target, endpoint):
    return Decision(Mode.LAB, target, IP, "lab", url=target, endpoint=endpoint)


def refuse(target):
    return Decision(Mode.REFUSE, target, None, "refused for test")


class FakeGovern:
    """Maps 172.30.0.10:3000 -> 127.0.0.1:3000 like the real governor; counts calls.
    `script` lets a test override the Decision for the Nth call."""
    def __init__(self, script=None):
        self.calls = []
        self.script = script or {}

    def __call__(self, target):
        self.calls.append(target)
        n = len(self.calls)
        if n in self.script:
            return self.script[n](target)
        if target.startswith("http://172.30.0.10:3000"):
            return lab(target, target.replace("172.30.0.10", "127.0.0.1", 1))
        return refuse(target)


class Recorder:
    """Inner transport: records every request that actually reaches the wire."""
    def __init__(self, respond=None):
        self.requests = []
        self.respond = respond or (lambda req: httpx.Response(200, text="ok"))

    def __call__(self, request):
        self.requests.append(request)
        return self.respond(request)


def make(govern=None, respond=None, **kw):
    rec = Recorder(respond)
    gov = govern or FakeGovern()
    return LabClient(govern=gov, transport=httpx.MockTransport(rec), **kw), rec, gov


def test_dials_only_governor_endpoint():
    client, rec, _ = make()
    r = client.get("http://172.30.0.10:3000/rest/products?q=1")
    assert [str(q.url) for q in rec.requests] == ["http://127.0.0.1:3000/rest/products?q=1"]
    assert all(q.url.host == "127.0.0.1" for q in rec.requests)
    assert r.status == 200 and r.endpoint == "http://127.0.0.1:3000/rest/products?q=1"
    assert r.target_url == "http://172.30.0.10:3000/rest/products?q=1"


@pytest.mark.parametrize("decision", [
    refuse("x"),
    Decision(Mode.LAB, "x", IP, "lab, bare ip", url=None, endpoint=None),
])
def test_refused_or_endpointless_sends_nothing(decision):
    client, rec, _ = make(govern=lambda t: decision)
    with pytest.raises(Refused) as e:
        client.get("http://172.30.0.10:3000/")
    assert rec.requests == []
    assert e.value.decision is decision
    assert ("governor:" if decision.mode is Mode.REFUSE else "no endpoint") in e.value.reason


@pytest.mark.parametrize("endpoint", [
    "http://172.30.0.10:3000/",          # the lab IP itself (would route to the LAN on Docker Desktop)
    "http://10.0.0.5/",
    "http://localhost:3000/",            # a name, not the loopback literal
    "http://127.0.0.2:3000/",            # loopback range, but not THE gateway address
    "http://user@127.0.0.1:3000/",
    "ftp://127.0.0.1:3000/",
    "http://127.0.0.1/",                 # no explicit gateway port
])
def test_non_loopback_endpoint_refused_even_if_governor_says_lab(endpoint):
    """Defense in depth against a governor bug: LAB with a bad endpoint still sends nothing."""
    client, rec, _ = make(govern=lambda t: lab(t, endpoint))
    with pytest.raises(Refused):
        client.get("http://172.30.0.10:3000/")
    assert rec.requests == []


def test_governor_rerun_every_call():
    gov = FakeGovern(script={2: refuse})  # lab stops between request 1 and 2
    client, rec, _ = make(govern=gov)
    client.get("http://172.30.0.10:3000/a")
    with pytest.raises(Refused):
        client.get("http://172.30.0.10:3000/a")  # same URL: a cached answer would wrongly allow it
    client.get("http://172.30.0.10:3000/a")
    assert len(gov.calls) == 3
    assert len(rec.requests) == 2


@pytest.mark.parametrize("url", ["http://172.30.0.10:3000/", "http://127.0.0.1:3000/", "http://evil.invalid/"])
def test_internal_client_cannot_dial_unpermitted(url):
    """No path around get(): the underlying connection refuses anything not authorized
    by the governor within the current get() call."""
    client, rec, _ = make()
    with pytest.raises(Refused):
        client._http.get(url)
    assert rec.requests == []


def test_permit_is_one_shot():
    client, rec, _ = make()
    client.get("http://172.30.0.10:3000/a")
    with pytest.raises(Refused):
        client._http.get("http://127.0.0.1:3000/a")  # the endpoint that WAS permitted, reused
    assert len(rec.requests) == 1


def test_redirects_not_followed():
    client, rec, _ = make(respond=lambda req: httpx.Response(302, headers={"Location": "http://evil.invalid/"}))
    r = client.get("http://172.30.0.10:3000/")
    assert r.status == 302 and r.headers["location"] == "http://evil.invalid/"
    assert len(rec.requests) == 1


@pytest.fixture
def loopback_server():
    """A real HTTP server on 127.0.0.1 (ephemeral port), recording request paths."""
    import http.server
    import threading
    seen = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.path)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"direct")

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1], seen
    srv.shutdown()


def test_ignores_proxy_env_with_real_transport(monkeypatch, loopback_server):
    """Real connection code, real socket: with proxy env vars pointing at a dead host, the
    request must still arrive DIRECTLY at the loopback endpoint (a proxy would also bypass
    the guard and carry lab traffic off-box)."""
    port, seen = loopback_server
    for var in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.setenv(var, "http://10.255.255.1:9")
    for var in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(var, raising=False)
    client = LabClient(govern=lambda t: lab(t, f"http://127.0.0.1:{port}/a"), timeout=3)
    r = client.get("http://172.30.0.10:3000/a")
    assert r.status == 200 and r.body == "direct" and seen == ["/a"]


def test_env_trust_disabled():
    """Belt and braces under the behavioral test above: the client never consults the
    environment (proxies, cert overrides), whatever transport it is given."""
    client, _, _ = make()
    assert client._http._trust_env is False


def test_permit_consumed_on_use():
    """A permit authorizes exactly one request: a second request issued while the first is
    in flight (piggybacking on the same get()) is refused, even to the same endpoint."""
    attempts = []

    def respond(req):
        try:
            client._http.get(str(req.url))
            attempts.append("allowed")
        except Refused:
            attempts.append("refused")
        return httpx.Response(200, text="ok")

    client, rec, _ = make(respond=respond)
    client.get("http://172.30.0.10:3000/a")
    assert attempts == ["refused"] and len(rec.requests) == 1


def test_permit_authorizes_exact_url_only():
    client, rec, _ = make()
    client._permit = httpx.URL("http://127.0.0.1:3000/a")
    with pytest.raises(Refused):
        client._http.get("http://127.0.0.1:3000/admin")
    assert rec.requests == []


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE", "PATCH"])
def test_permit_authorizes_get_only(method):
    """Even with a valid permit for the exact URL, write verbs are refused (ideators observe)."""
    client, rec, _ = make()
    client._permit = httpx.URL("http://127.0.0.1:3000/a")
    with pytest.raises(Refused):
        client._http.request(method, "http://127.0.0.1:3000/a")
    assert rec.requests == []


def test_body_capped():
    client, _, _ = make(respond=lambda req: httpx.Response(200, content=b"x" * 5_000_000), max_bytes=1000)
    r = client.get("http://172.30.0.10:3000/main.js")
    assert len(r.body) <= 1000 and r.truncated is True


def test_small_body_not_truncated():
    client, _, _ = make(respond=lambda req: httpx.Response(200, text="<title>OWASP Juice Shop</title>"))
    r = client.get("http://172.30.0.10:3000/")
    assert r.truncated is False and "Juice Shop" in r.body and r.elapsed_ms >= 0


def test_only_get_exists():
    """Ideators observe; the client offers no write verbs at all (capability absence)."""
    public = {n for n in dir(LabClient) if not n.startswith("_")}
    assert public <= {"get", "close"}, public


# --- structural: the codebase can't silently grow a second network path ----------

NETWORK_MODULES = {"httpx", "requests", "urllib3", "aiohttp", "socket", "ssl", "websockets",
                   "urllib.request", "http.client", "asyncio"}
ALLOWED = {"httpx": {"labclient.py"}, "ollama": {"llm.py"}, "subprocess": {"lab.py"}}


def _imports(path: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            names |= {f"{node.module}.{a.name}" for a in node.names}
    return names


def _violations():
    out = []
    for path in sorted(PKG.rglob("*.py")):
        for name in _imports(path):
            root = name.split(".")[0]
            hit = next((m for m in NETWORK_MODULES | set(ALLOWED) if name == m or name.startswith(m + ".")
                        or root == m), None)
            if hit and path.name not in ALLOWED.get(hit.split(".")[0], set()):
                out.append(f"{path.relative_to(PKG.parent)} imports {name}")
    return out


def test_only_labclient_touches_the_network():
    """httpx (target traffic) only in labclient.py; ollama (model traffic, localhost) only in
    llm.py; subprocess (docker CLI) only in lab.py; no other networking module anywhere."""
    assert _violations() == []


def test_structural_check_catches_a_second_network_path(tmp_path, monkeypatch):
    rogue = PKG / "_rogue_probe.py"
    rogue.write_text("import socket\nfrom httpx import Client\n", encoding="utf-8")
    try:
        found = _violations()
    finally:
        rogue.unlink()
    assert any("_rogue_probe.py imports socket" in v for v in found)
    assert any("_rogue_probe.py imports httpx" in v for v in found)
