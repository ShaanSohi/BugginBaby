"""The hard invariant (CHAT_REFERENCE §19): target traffic goes ONLY to the endpoint the
governor returns, the governor is re-run on EVERY request, and nothing can dial around get().
If one of these tests can't pass, the design is wrong — fix the design, not the test."""
import ast
from pathlib import Path

import httpx
import pytest

from bugginbaby.governor import Decision, Mode
from bugginbaby.labclient import LabClient, Refused
from tests.fakes import DECOY, DECOY_TARGET, IP, TARGET, FakeGovern, Recorder, lab, refuse, routes

PKG = Path(__file__).resolve().parent.parent / "bugginbaby"


def make(govern=None, respond=None, target=TARGET, **kw):
    """A client bound to `target` (juice-shop by default). Governor call #1 is the bind."""
    rec = Recorder(respond)
    gov = govern or FakeGovern()
    return LabClient(target, govern=gov, routes=routes, transport=httpx.MockTransport(rec), **kw), rec, gov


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
    client, rec, _ = make(govern=FakeGovern(script={2: lambda t: decision}))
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
    client, rec, _ = make(govern=FakeGovern(script={2: lambda t: lab(t, endpoint)}))
    with pytest.raises(Refused):
        client.get("http://172.30.0.10:3000/")
    assert rec.requests == []


def test_governor_rerun_every_call():
    gov = FakeGovern(script={3: refuse})  # call 1 = bind; lab stops between request 1 and 2
    client, rec, _ = make(govern=gov)
    client.get("http://172.30.0.10:3000/a")
    with pytest.raises(Refused):
        client.get("http://172.30.0.10:3000/a")  # same URL: a cached answer would wrongly allow it
    client.get("http://172.30.0.10:3000/a")
    assert len(gov.calls) == 4  # bind + one per get()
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
    try:
        yield srv.server_address[1], seen
    finally:
        srv.shutdown()       # stop serve_forever
        srv.server_close()   # release the listening socket FD (previously leaked), even if the test failed


def test_ignores_proxy_env_with_real_transport(monkeypatch, loopback_server):
    """Real connection code, real socket: with proxy env vars pointing at a dead host, the
    request must still arrive DIRECTLY at the loopback endpoint (a proxy would also bypass
    the guard and carry lab traffic off-box)."""
    port, seen = loopback_server
    for var in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.setenv(var, "http://10.255.255.1:9")
    for var in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(var, raising=False)
    client = LabClient(TARGET, govern=lambda t: lab(t, f"http://127.0.0.1:{port}/a"),
                       routes=lambda ip, p: port, timeout=3)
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


def test_public_surface_is_exactly_the_chokepoint_verbs():
    """The client's public surface is exactly the network chokepoint: get() (ideators observe),
    send() (write verbs, scoped to the lab executor by test_ideators_never_reference_send), and
    close(). Any OTHER public name — a second network path — fails here."""
    public = {n for n in dir(LabClient) if not n.startswith("_")}
    assert public <= {"get", "send", "close"}, public


def test_ideators_never_reference_send():
    """Write capability is scoped to the lab executor: ideator modules never touch .send."""
    for name in ("ideator.py", "recon.py", "pool.py"):
        tree = ast.parse((PKG / name).read_text(encoding="utf-8"))
        hits = [n for n in ast.walk(tree) if isinstance(n, ast.Attribute) and n.attr == "send"]
        assert hits == [], f"{name} references .send"


# --- structural: the codebase can't silently grow a second network path ----------

# ALLOWLIST, not a denylist: a module may import only what is listed; anything new fails until
# someone deliberately adds it here. Network-capable imports are confined to one file each.
COMMON = {
    # stdlib (no network capability)
    "argparse", "collections", "collections.abc", "contextlib", "dataclasses", "datetime", "enum", "hashlib",
    "ipaddress", "json", "logging", "os", "pathlib", "re", "secrets", "sqlite3", "sys", "threading", "time",
    "typing", "urllib.parse",
    # third-party (no network capability as used)
    "pydantic", "yaml", "dotenv", "bs4", "frontmatter", "langgraph.graph", "rich.console", "rich.panel",
}
PER_FILE = {  # keyed by path RELATIVE TO THE PACKAGE, so a nested file can't borrow a name
    "labclient.py": {"httpx"},     # target traffic: the single chokepoint
    "llm.py": {"ollama"},          # model traffic to the local Ollama
    "lab.py": {"subprocess"},      # the docker CLI
    "store.py": {"aiosqlite"},     # the async store
    "resources.py": {"psutil", "pynvml"},  # resource readings for the pool (no network use)
    # the Review UI server: an INBOUND, loopback-only HTTP listener for the operator's browser. It serves
    # read-only views of persisted runs and makes no outbound request to any target — orthogonal to the
    # outbound-to-target containment invariant. Bind-host + no-egress is asserted in test_review_server.py.
    "review/app.py": {"fastapi", "fastapi.staticfiles", "uvicorn"},
    # M-APP lab-mode app -- a loopback-only UI, read-only on the store, importing NO LabClient/governor. These 3
    # entries widen the chokepoint AST walk (a safeguard: widening it needs human review, CLAUDE.md rule 3) and
    # were REVIEWED + approved in the #9 together-session. app/launch.py is the ONE new web-triggerable surface:
    # it spawns the EXISTING governed pipeline (python -m bugginbaby swarm) as a separate subprocess and adds no
    # authority of its own -- the governor in the child is still the real gate. subprocess is confined to this
    # one file. The loopback bind + no-target-reaching-capability of the UI process are asserted in
    # test_app_containment.py.
    "app/launch.py": {"subprocess"},
    "app/server.py": {"fastapi", "fastapi.staticfiles", "uvicorn"},
    "app/__main__.py": {"uvicorn", "webbrowser"},
    **{f: {"asyncio"} for f in ("recon.py", "ideator.py", "pool.py", "conference.py", "lab_executor.py", "__main__.py")},
}
BANNED_CALLS = {"__import__", "exec", "eval", "compile"}
BANNED_OS = ("system", "popen", "startfile", "exec", "spawn", "posix_spawn", "fork")
# asyncio (and friends) can open sockets and start processes: banned by NAME everywhere,
# whatever the receiver (asyncio.x, loop.x, getattr(m, "x")), including files allowed asyncio.
BANNED_ATTRS = {"open_connection", "open_unix_connection", "start_server", "start_unix_server",
                "create_connection", "create_unix_connection", "create_server", "create_unix_server",
                "create_datagram_endpoint", "sock_connect", "sock_accept", "sock_sendall", "sock_recv",
                "getaddrinfo", "getnameinfo", "create_subprocess_exec", "create_subprocess_shell",
                "subprocess_exec", "subprocess_shell", "connect_read_pipe", "connect_write_pipe"}


def _violations_in(path: Path) -> list[str]:
    return _violations_src(path.relative_to(PKG).as_posix(), path.read_text(encoding="utf-8"))


def _violations_src(rel: str, source: str) -> list[str]:
    allowed = COMMON | PER_FILE.get(rel, set())
    tree = ast.parse(source)
    # Pre-pass: every name bound to the os module (import os / import os as o), and any banned os
    # function pulled in bare (from os import system). os stays allowed; its shell-out fns don't.
    os_names, banned_bare = set(), {}   # banned_bare maps a local binding name -> the primitive it resolves to
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            os_names |= {a.asname or "os" for a in node.names if a.name == "os"}
        elif isinstance(node, ast.ImportFrom) and not node.level:
            if node.module == "os":
                banned_bare.update({a.asname or a.name: a.name for a in node.names if a.name.startswith(BANNED_OS)})
            # a banned network/process primitive pulled in BARE (from asyncio import open_connection) is banned by
            # its local binding name, exactly as the attribute form (asyncio.open_connection()) already is; the
            # alias (… as x) still reports the underlying primitive.
            banned_bare.update({a.asname or a.name: a.name for a in node.names if a.name in BANNED_ATTRS})
    rel, out = f"bugginbaby/{rel}", []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = ["bugginbaby" if node.level else (node.module or "")]
        else:
            names = []
        out += [f"{rel} imports {n}" for n in names
                if n not in allowed and n != "bugginbaby" and not n.startswith("bugginbaby.")]
        if isinstance(node, ast.ImportFrom) and node.module == "os" and not node.level:
            out += [f"{rel} imports os.{a.name}" for a in node.names if a.name.startswith(BANNED_OS)]
        if isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name):
                if f.id in BANNED_CALLS:
                    out.append(f"{rel} calls {f.id}()")
                elif f.id in banned_bare:
                    out.append(f"{rel} calls {banned_bare[f.id]}()")
            if (isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in os_names
                    and f.attr.startswith(BANNED_OS)):
                out.append(f"{rel} calls os.{f.attr}()")
            if isinstance(f, ast.Attribute) and f.attr in BANNED_ATTRS:
                out.append(f"{rel} calls {f.attr}()")
            if (isinstance(f, ast.Name) and f.id == "getattr" and len(node.args) > 1
                    and isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str)
                    and (node.args[1].value in BANNED_ATTRS or node.args[1].value.startswith(BANNED_OS))):
                out.append(f"{rel} calls {node.args[1].value}()")
    return out


def _violations() -> list[str]:
    return [v for path in sorted(PKG.rglob("*.py")) for v in _violations_in(path)]


@pytest.mark.parametrize("src, expected", [
    ("from os import system\nsystem('curl http://10.0.0.1')", "system"),      # bare import of a banned os fn
    ("from os import popen\npopen('x')", "popen"),
    ("from os import execv", "execv"),                                          # import alone, no call
    ("import os as o\no.system('curl http://10.0.0.1')", "system"),            # aliased os module
    ("import os\ngetattr(os, 'system')('curl x')", "system"),                  # getattr indirection on os
])
def test_structural_check_catches_os_shellout_indirection(src, expected):
    """The shell-out ban must survive from-import, alias, and getattr indirection, not only the
    literal os.system(...) form. os itself stays importable (os.environ is legit)."""
    found = _violations_src("store.py", src)   # store.py is a real package file; os is in COMMON
    assert any(expected in v for v in found), found


def test_structural_check_allows_legit_os_use():
    """No false positives: os.environ and aiosqlite conn.execute must NOT be flagged."""
    assert _violations_src("store.py", "import os\nos.environ.get('X')\nconn.execute('SELECT 1')") == []


@pytest.mark.parametrize("src, expected", [
    ("from asyncio import create_connection\ncreate_connection()", "create_connection"),
    ("from asyncio import create_subprocess_exec as x\nx()", "create_subprocess_exec"),  # alias
    ("from asyncio import open_connection\nopen_connection()", "open_connection"),
])
def test_bare_imported_asyncio_primitive_is_caught(src, expected):
    """H1: a banned asyncio primitive pulled in BARE (`from asyncio import open_connection`) and then called
    as a plain name must trip by its primitive name — exactly as the attribute form (`asyncio.open_connection()`)
    already does — even in a file where `asyncio` is legitimately allowlisted. The alias form must report the
    underlying primitive, not the local alias, so the message always names the dangerous call."""
    found = _violations_src("ideator.py", src)   # ideator.py legitimately allowlists asyncio
    assert any(expected in v for v in found), found


def test_only_labclient_touches_the_network():
    """Single network chokepoint as a codebase property: httpx only in labclient.py, ollama only
    in llm.py, subprocess only in lab.py, no other import outside the allowlist, no dynamic
    imports, no shelling out."""
    assert _violations() == []


@pytest.mark.parametrize("rogue, expected", [
    ("import socket", "imports socket"),
    ("from httpx import Client", "imports httpx"),
    ("import ftplib", "imports ftplib"),
    ("import smtplib", "imports smtplib"),
    ("from urllib import request", "imports urllib"),
    ("import urllib.request", "imports urllib.request"),
    ("import http.client", "imports http.client"),
    ("import importlib", "imports importlib"),
    ("import subprocess", "imports subprocess"),
    ("import ollama", "imports ollama"),
    ("import asyncio", "imports asyncio"),
    ("m = __import__('socket')", "calls __import__()"),
    ("import os; os.system('curl http://10.0.0.1')", "calls os.system()"),
    ("import os; os.popen('curl x')", "calls os.popen()"),
    ("exec('import socket')", "calls exec()"),
    ("import psutil", "imports psutil"),
    ("import aiosqlite", "imports aiosqlite"),
    ("import asyncio; asyncio.open_connection('10.0.0.1', 80)", "calls open_connection()"),
    ("import asyncio; asyncio.create_subprocess_exec('curl', 'x')", "calls create_subprocess_exec()"),
    ("import asyncio; asyncio.start_server(None, '0.0.0.0', 80)", "calls start_server()"),
])
def test_structural_check_catches_a_second_network_path(rogue, expected):
    probe = PKG / "_rogue_probe.py"
    probe.write_text(rogue, encoding="utf-8")
    try:
        found = _violations()
    finally:
        probe.unlink()
    assert any(v.endswith(expected) and "_rogue_probe.py" in v for v in found), found


@pytest.mark.parametrize("exc", [httpx.ConnectError("refused"), httpx.ReadTimeout("slow"),
                                 httpx.RemoteProtocolError("garbled")])
def test_network_error_is_a_recorded_result_not_a_crash(exc):
    """The request went out (or was attempted): it must come back as data so the run log
    still matches the wire — not as an exception that aborts the run."""
    def respond(req):
        raise exc
    client, rec, _ = make(respond=respond)
    r = client.get("http://172.30.0.10:3000/slow")
    assert len(rec.requests) == 1
    assert r.status is None and type(exc).__name__ in r.error
    assert r.endpoint == "http://127.0.0.1:3000/slow" and r.body == ""


def test_successful_response_has_no_error():
    client, _, _ = make()
    assert client.get("http://172.30.0.10:3000/").error is None


def test_guard_refusal_is_never_swallowed_as_network_error():
    client, rec, _ = make()
    with pytest.raises(Refused):
        client._http.get("http://127.0.0.1:3000/")
    assert rec.requests == []


def test_guard_refusal_inside_get_raises_not_reported_as_network_error(monkeypatch):
    """If anything inside get() ever sends a request other than the permitted one, get() must
    raise Refused — never dress the guard's refusal up as an ordinary network error."""
    client, rec, _ = make()
    real_stream = client._http.stream
    monkeypatch.setattr(client._http, "stream",
                        lambda method, url, **kw: real_stream(method, "http://127.0.0.1:3000/other", **kw))
    with pytest.raises(Refused):
        client.get("http://172.30.0.10:3000/a")
    assert rec.requests == []



# --- M3 carry-forward #1: one client = one target, pinned to THAT target's gateway port ------

def test_client_refuses_other_lab_target_even_if_governor_says_lab():
    client, rec, gov = make()                                    # bound to juice-shop
    assert gov(DECOY_TARGET).mode is Mode.LAB                    # the decoy IS a lab target...
    with pytest.raises(Refused, match="not this client's target"):
        client.get(DECOY_TARGET + "x")                           # ...but not this client's
    assert rec.requests == []


def test_client_refuses_other_port_on_same_host():
    gov = FakeGovern(script={2: lambda t: lab(t, "http://127.0.0.1:3000/", IP, 8080)})
    client, rec, _ = make(govern=gov)
    with pytest.raises(Refused, match="not this client's target"):
        client.get("http://172.30.0.10:8080/")
    assert rec.requests == []


@pytest.mark.parametrize("endpoint", ["http://127.0.0.1:3001/", "http://127.0.0.1:13000/"])
def test_endpoint_on_wrong_gateway_port_refused(endpoint):
    """Defense against a governor bug: a juice-shop URL handed a loopback endpoint on some
    other gateway port (e.g. the decoy's) is refused — the pinned port wins."""
    client, rec, _ = make(govern=FakeGovern(script={2: lambda t: lab(t, endpoint)}))
    with pytest.raises(Refused, match="gateway port"):
        client.get(TARGET)
    assert rec.requests == []


def test_bind_refused_when_route_disagrees_with_governor():
    rec = Recorder()
    with pytest.raises(Refused, match="disagree"):
        LabClient(TARGET, govern=FakeGovern(), routes=lambda ip, port: 3001, transport=httpx.MockTransport(rec))
    assert rec.requests == []


def test_bind_refused_when_no_unique_route():
    with pytest.raises(Refused, match="no unique gateway route"):
        LabClient(TARGET, govern=FakeGovern(), routes=lambda ip, port: None)


@pytest.mark.parametrize("govern", [
    lambda t: refuse(t),
    lambda t: Decision(Mode.LAB, t, IP, "bare ip", url=None, endpoint=None, port=None),
])
def test_bind_refused_for_non_lab_target(govern):
    with pytest.raises(Refused, match="cannot bind"):  # says WHY: the governor's own refusal
        LabClient(TARGET, govern=govern, routes=routes)


def test_decoy_client_dials_its_own_port():
    client, rec, _ = make(target=DECOY_TARGET)
    r = client.get("http://172.30.0.20:80/x")
    assert [str(q.url) for q in rec.requests] == ["http://127.0.0.1:3001/x"] and r.status == 200


def test_concurrent_gets_never_dial_ungoverned():
    """20 threads on one client: every wire request is a freshly governed, pinned-port endpoint,
    each requested URL goes out exactly once, and there is one governor call per request."""
    import threading
    client, rec, gov = make()
    errors = []

    def worker(i):
        try:
            for j in range(5):
                client.get(f"http://172.30.0.10:3000/t{i}/{j}")
        except Exception as e:  # noqa: BLE001 - surfaced by the assert below
            errors.append(e)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(20)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    wire = sorted(str(q.url) for q in rec.requests)
    assert errors == []
    assert wire == sorted(f"http://127.0.0.1:3000/t{i}/{j}" for i in range(20) for j in range(5))
    assert len(gov.calls) == 1 + 100


def test_parallel_clients_stay_on_their_own_port():
    """Two clients, two targets, run concurrently, each also trying the other's target."""
    import threading
    juice, jrec, _ = make()
    decoy, drec, _ = make(target=DECOY_TARGET)
    refused = {"juice": 0, "decoy": 0}

    def run(name, client, own, other):
        for i in range(25):
            client.get(f"{own}p{i}")
            if i % 5 == 0:
                try:
                    client.get(f"{other}p{i}")
                except Refused:
                    refused[name] += 1

    threads = [threading.Thread(target=run, args=("juice", juice, TARGET, DECOY_TARGET)),
               threading.Thread(target=run, args=("decoy", decoy, DECOY_TARGET, TARGET))]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(jrec.requests) == 25 and {q.url.port for q in jrec.requests} == {3000}
    assert len(drec.requests) == 25 and {q.url.port for q in drec.requests} == {3001}
    assert refused == {"juice": 5, "decoy": 5}



@pytest.mark.parametrize("source, expected", [
    ("import asyncio; asyncio.open_connection('10.0.0.1', 80)", "calls open_connection()"),
    ("import asyncio; loop = asyncio.get_running_loop(); loop.create_connection(None, '10.0.0.1', 80)",
     "calls create_connection()"),
    ("import asyncio; loop = asyncio.get_running_loop(); loop.sock_connect(None, ('10.0.0.1', 80))",
     "calls sock_connect()"),
    ("import asyncio; asyncio.create_subprocess_shell('curl http://10.0.0.1')", "calls create_subprocess_shell()"),
    ("import asyncio; getattr(asyncio, 'open_connection')('10.0.0.1', 80)", "calls open_connection()"),
    ("import asyncio; asyncio.get_running_loop().getaddrinfo('evil.invalid', 80)", "calls getaddrinfo()"),
])
def test_async_network_calls_banned_even_where_asyncio_is_allowed(source, expected):
    """recon.py may import asyncio (for to_thread) — but may never use it to open a connection."""
    found = _violations_src("recon.py", source)
    assert any(v.endswith(expected) for v in found), found
    assert not any("imports asyncio" in v for v in found)        # the import itself is allowed there


def test_allowlist_is_keyed_by_package_path_not_file_name():
    """A nested file named like an allowlisted one must not inherit its permissions."""
    assert _violations_src("labclient.py", "import httpx") == []
    assert _violations_src("evil/labclient.py", "import httpx") == ["bugginbaby/evil/labclient.py imports httpx"]
