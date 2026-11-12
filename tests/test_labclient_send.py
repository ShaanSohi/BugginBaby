"""Task 1 (M5): LabClient.send() carries write verbs through the SAME containment guards as
get(), with a one-shot permit generalized to (method, url, body-digest, headers) that _Guard
compares EXACTLY. send() adds a verb capability; it must never relax a containment guard.
If one of these can't pass, the design is wrong — fix the design, not the test."""
import hashlib

import httpx
import pytest

from bugginbaby.labclient import LabResponse, Refused, _Permit
from tests.fakes import DECOY, IP, TARGET, FakeGovern, Recorder, lab, refuse, routes

from bugginbaby.labclient import LabClient


def make(govern=None, respond=None, target=TARGET, **kw):
    """A client bound to `target` (juice-shop by default). Governor call #1 is the bind."""
    rec = Recorder(respond)
    gov = govern or FakeGovern()
    return LabClient(target, govern=gov, routes=routes, transport=httpx.MockTransport(rec), **kw), rec, gov


def _permit_for(method, url, body=b"", headers=()):
    return _Permit(method, httpx.URL(url), hashlib.sha256(body).hexdigest(), tuple(headers))


# --- the write path reaches the bound lab target under the same guards --------------------

def test_send_post_reaches_bound_lab_target():
    client, rec, _ = make()
    r = client.send("POST", "http://172.30.0.10:3000/rest/user/login", body=b'{"u":"x"}')
    assert isinstance(r, LabResponse)
    assert len(rec.requests) == 1
    q = rec.requests[0]
    assert q.method == "POST"
    assert str(q.url) == "http://127.0.0.1:3000/rest/user/login"   # dialled the loopback gateway
    assert q.read() == b'{"u":"x"}'                                 # the exact body
    assert r.status == 200 and r.endpoint == "http://127.0.0.1:3000/rest/user/login"


def test_send_forwards_permitted_headers():
    """Positive path for the header pin: a caller header reaches the wire unchanged."""
    client, rec, _ = make()
    client.send("POST", TARGET, headers={"X-Token": "secret"}, body=b"x")
    assert rec.requests[0].headers["X-Token"] == "secret"


def test_send_reruns_governor_every_call():
    client, rec, gov = make()
    before = len(gov.calls)                 # 1 (the bind)
    client.send("POST", TARGET, body=b"a")
    client.send("DELETE", TARGET)
    assert len(gov.calls) == before + 2     # one governor call per send()


def test_send_refuses_when_governor_not_lab():
    client, rec, _ = make(govern=FakeGovern(script={2: refuse}))
    with pytest.raises(Refused):
        client.send("POST", TARGET, body=b"a")
    assert rec.requests == []


def test_send_dials_only_loopback_gateway():
    """A decision whose endpoint is the lab IP itself (not the loopback gateway) sends nothing."""
    client, rec, _ = make(govern=FakeGovern(script={2: lambda t: lab(t, "http://172.30.0.10:3000/")}))
    with pytest.raises(Refused):
        client.send("POST", TARGET, body=b"a")
    assert rec.requests == []


def test_send_refuses_wrong_bound_target():
    gov = FakeGovern(script={2: lambda t: lab(t, "http://127.0.0.1:3000/", DECOY, 80)})
    client, rec, _ = make(govern=gov)
    with pytest.raises(Refused, match="not this client's target"):
        client.send("POST", TARGET, body=b"a")
    assert rec.requests == []


def test_send_refuses_wrong_pinned_port():
    gov = FakeGovern(script={2: lambda t: lab(t, "http://127.0.0.1:3001/")})
    client, rec, _ = make(govern=gov)
    with pytest.raises(Refused, match="gateway port"):
        client.send("POST", TARGET, body=b"a")
    assert rec.requests == []


def test_send_permit_is_one_shot():
    """The permit authorizes exactly one request: a second issue of the same built request,
    piggybacking on the same send(), is refused (permit consumed)."""
    attempts = []

    def respond(req):
        try:
            client._http.request("POST", str(req.url), content=req.read())
            attempts.append("allowed")
        except Refused:
            attempts.append("refused")
        return httpx.Response(200, text="ok")

    client, rec, _ = make(respond=respond)
    client.send("POST", TARGET, body=b"a")
    assert attempts == ["refused"] and len(rec.requests) == 1


# --- mutations: _Guard compares the permit EXACTLY (method, url, body, header) --------------

def test_guard_refuses_swapped_body():
    client, rec, _ = make()
    url = "http://127.0.0.1:3000/a"
    client._permit = _permit_for("POST", url, b"intended")
    with pytest.raises(Refused):
        client._http.request("POST", url, content=b"TAMPERED")
    assert rec.requests == []


def test_guard_refuses_swapped_verb():
    client, rec, _ = make()
    url = "http://127.0.0.1:3000/a"
    client._permit = _permit_for("POST", url, b"x")
    with pytest.raises(Refused):
        client._http.request("DELETE", url, content=b"x")
    assert rec.requests == []


def test_guard_refuses_swapped_url():
    client, rec, _ = make()
    client._permit = _permit_for("POST", "http://127.0.0.1:3000/a", b"x")
    with pytest.raises(Refused):
        client._http.request("POST", "http://127.0.0.1:3000/b", content=b"x")
    assert rec.requests == []


def test_guard_refuses_swapped_header():
    client, rec, _ = make()
    url = "http://127.0.0.1:3000/a"
    client._permit = _permit_for("POST", url, b"x", (("X-Token", "secret"),))
    with pytest.raises(Refused):
        client._http.request("POST", url, content=b"x", headers={"X-Token": "TAMPERED"})
    assert rec.requests == []


def test_guard_refuses_request_without_permit():
    client, rec, _ = make()
    client._permit = None
    with pytest.raises(Refused):
        client._http.request("POST", "http://127.0.0.1:3000/a", content=b"x")
    assert rec.requests == []


# --- containment mutations through the write path ------------------------------------------

def test_send_cannot_bypass_governor_rerun():
    """Govern flips to REFUSE after the bind: a later send() is refused (never a cached bind)."""
    gov = FakeGovern(script={3: refuse})      # 1 = bind, 2 = first send OK, 3 = refuse
    client, rec, _ = make(govern=gov)
    client.send("POST", TARGET, body=b"x")
    with pytest.raises(Refused):
        client.send("POST", TARGET, body=b"x")
    assert len(rec.requests) == 1


def test_send_cannot_bypass_port_pin():
    """Route table drifts so the governor's endpoint port != the pinned port: refused."""
    gov = FakeGovern(script={2: lambda t: lab(t, "http://127.0.0.1:9999/")})
    client, rec, _ = make(govern=gov)
    with pytest.raises(Refused, match="gateway port"):
        client.send("POST", TARGET, body=b"x")
    assert rec.requests == []


def test_send_trust_env_false():
    """The client never consults the environment (proxies, netrc) on the write path either."""
    client, _, _ = make()
    assert client._http._trust_env is False


def test_send_never_follows_redirects():
    client, rec, _ = make(respond=lambda req: httpx.Response(302, headers={"Location": "http://evil.invalid/"}))
    r = client.send("POST", TARGET, body=b"x")
    assert r.status == 302 and r.headers["location"] == "http://evil.invalid/"
    assert len(rec.requests) == 1


def test_send_body_capped():
    client, _, _ = make(respond=lambda req: httpx.Response(200, content=b"x" * 5_000_000), max_bytes=1000)
    r = client.send("POST", TARGET, body=b"q")
    assert len(r.body) <= 1000 and r.truncated is True
