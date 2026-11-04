from urllib.parse import urljoin

import httpx
import pytest

from bugginbaby.labclient import LabClient, Refused
from bugginbaby.recon import observe
from tests.fakes import FakeGovern, Recorder, refuse
from tests.fakes import routes as gateway_routes

pytestmark = pytest.mark.anyio


def collect(into):
    async def on_request(r):
        into.append(r)
    return on_request

TARGET = "http://172.30.0.10:3000/"

INDEX = """<!doctype html><html><head><title>OWASP Juice Shop</title>
<script src="polyfills.js"></script><script src="/main.js"></script>
<script src="https://cdn.evil.invalid/tracker.js"></script></head>
<body><a href="http://evil.invalid/x">x</a><a href="/#/about">about</a></body></html>"""
MAIN_JS = """const a="/rest/products/search?q=";fetch('/api/Users/');x("/rest/user/login");
y('/api/Challenges/');z("/rest/user/login");"""
ROBOTS = "User-agent: *\nDisallow: /ftp\n"


def site(routes=None):
    routes = {
        "/": lambda: httpx.Response(200, text=INDEX, headers={
            "X-Powered-By": "Express", "Access-Control-Allow-Origin": "*", "X-Frame-Options": "SAMEORIGIN",
            "Set-Cookie": "language=en; Path=/", "Server": "nginx"}),
        "/polyfills.js": lambda: httpx.Response(200, text="/* nothing */"),
        "/main.js": lambda: httpx.Response(200, text=MAIN_JS),
        "/robots.txt": lambda: httpx.Response(200, text=ROBOTS),
        "/ftp": lambda: httpx.Response(200, text="<!DOCTYPE html><html><head><meta charset='utf-8'>"
                                       + "<style>" + "body{margin:0}" * 40 + "</style><title>listing directory /ftp</title>"
                                       + "</head><body><a>acquisitions.md</a> <a>package.json.bak</a></body></html>"),
        "/api/Users/": lambda: httpx.Response(401, text="No Authorization header was found"),
        **(routes or {}),
    }

    def respond(req):
        handler = routes.get(req.url.path)
        return handler() if handler else httpx.Response(404, text="not found")
    return respond


def make(routes=None, govern=None):
    rec = Recorder(site(routes))
    gov = govern or FakeGovern()
    return LabClient(TARGET, govern=gov, routes=gateway_routes, transport=httpx.MockTransport(rec)), rec, gov


async def test_recon_extracts_stack_and_paths():
    client, _, _ = make()
    obs = await observe(TARGET, client)
    assert obs.status == 200 and obs.title == "OWASP Juice Shop"
    assert obs.headers_of_interest["x-powered-by"] == "Express"
    assert obs.headers_of_interest["access-control-allow-origin"] == "*"
    assert obs.headers_of_interest["set-cookie"] == "language"   # names only, never values
    assert obs.scripts == ["http://172.30.0.10:3000/polyfills.js", "http://172.30.0.10:3000/main.js"]
    assert obs.api_paths == ["/api/Challenges/", "/api/Users/", "/rest/products/search", "/rest/user/login"]
    assert obs.robots == ROBOTS
    probed = {p["path"]: p["status"] for p in obs.probed}
    assert probed["/ftp"] == 200 and probed["/api/Users/"] == 401
    assert list(probed)[0] == "/ftp"  # robots Disallow paths are probed first
    ftp = next(p for p in obs.probed if p["path"] == "/ftp")
    assert "acquisitions.md" in ftp["snippet"] and "<" not in ftp["snippet"]  # text, not markup


async def test_recon_summary_is_bounded_and_informative():
    client, _, _ = make()
    summary = (await observe(TARGET, client)).summary(max_chars=600)
    assert len(summary) <= 600
    assert "OWASP Juice Shop" in summary and "x-powered-by: Express" in summary


@pytest.mark.parametrize("budget", [1, 3, 5])
async def test_recon_respects_budget(budget):
    client, rec, _ = make()
    obs = await observe(TARGET, client, max_requests=budget)
    assert len(rec.requests) <= budget and obs.requests == len(rec.requests)


async def test_recon_never_fetches_other_origins():
    client, rec, gov = make()
    obs = await observe(TARGET, client)
    assert all(q.url.host == "127.0.0.1" for q in rec.requests)
    assert not any("evil" in c for c in gov.calls)  # not even asked of the governor
    logged = {r["url"] for r in obs.refused}
    assert {"https://cdn.evil.invalid/tracker.js", "http://evil.invalid/x"} <= logged


async def test_recon_regoverns_redirects():
    routes = {"/": lambda: httpx.Response(302, headers={"Location": "/index.html"}),
              "/index.html": lambda: httpx.Response(200, text=INDEX)}
    client, rec, gov = make(routes)
    obs = await observe(TARGET, client)
    assert "http://172.30.0.10:3000/index.html" in gov.calls      # re-governed in target space
    assert obs.title == "OWASP Juice Shop"


@pytest.mark.parametrize("location", ["http://evil.invalid/", "http://172.30.0.1:3000/", "//evil.invalid/x"])
async def test_recon_does_not_follow_offsite_redirects(location):
    """An off-origin Location is logged, never fetched, never even put to the governor."""
    client, rec, gov = make({"/": lambda: httpx.Response(302, headers={"Location": location})})
    obs = await observe(TARGET, client)
    resolved = urljoin(TARGET, location)
    assert resolved in {r["url"] for r in obs.refused}
    assert resolved not in gov.calls


async def test_recon_stops_cleanly_on_refusal():
    gov = FakeGovern(script={n: refuse for n in range(4, 100)})  # call 1 = bind; lab gone after 2 requests
    client, rec, _ = make(govern=gov)
    obs = await observe(TARGET, client)
    assert len(rec.requests) == 2
    assert any("refused" in r["reason"] for r in obs.refused)


async def test_recon_root_refused_raises():
    client, rec, _ = make(govern=FakeGovern(script={n: refuse for n in range(2, 100)}))
    with pytest.raises(Refused):
        await observe(TARGET, client)
    assert rec.requests == []


async def test_recon_is_get_only():
    client, rec, _ = make()
    await observe(TARGET, client)
    assert rec.requests and {q.method for q in rec.requests} == {"GET"}


async def test_recon_reports_each_response():
    seen = []
    client, rec, _ = make()
    await observe(TARGET, client, on_request=collect(seen))
    assert len(seen) == len(rec.requests) and all(r.endpoint.startswith("http://127.0.0.1:3000/") for r in seen)


async def test_recon_records_network_errors_and_continues():
    def timeout():
        raise httpx.ReadTimeout("slow")
    seen = []
    client, rec, _ = make({"/ftp": timeout})
    obs = await observe(TARGET, client, on_request=collect(seen))
    ftp = next(p for p in obs.probed if p["path"] == "/ftp")
    assert ftp["status"] is None and "ReadTimeout" in ftp["error"]
    assert any(p["path"] == "/api/Users/" for p in obs.probed)        # kept going after the error
    assert obs.requests == len(rec.requests) == len(seen)               # the failed attempt is counted + reported


@pytest.mark.parametrize("src", ["/bad path.js", "/bad\\path.js", "/café.js"])
async def test_malformed_target_urls_logged_not_fetched_and_recon_continues(src):
    """Target content can contain URLs the governor will refuse; that must not end recon."""
    page = INDEX.replace('<script src="/main.js"></script>', f'<script src="{src}"></script><script src="/main.js"></script>')
    client, rec, gov = make({"/": lambda: httpx.Response(200, text=page)})
    obs = await observe(TARGET, client)
    assert any("malformed" in r["reason"] for r in obs.refused)
    assert not any("bad" in c or "caf" in c for c in gov.calls)          # never even governed
    assert obs.api_paths and obs.probed                                # recon reached the probing stage


async def test_single_refused_url_does_not_end_recon():
    """One URL refused (e.g. governor rejects that path) is logged; recon carries on."""
    class Gov(FakeGovern):
        def __call__(self, target):
            if target.endswith("/polyfills.js"):
                self.calls.append(target)
                return refuse(target)
            return super().__call__(target)
    client, rec, gov = make(govern=Gov())
    obs = await observe(TARGET, client)
    assert any(r["url"].endswith("/polyfills.js") for r in obs.refused)
    assert obs.api_paths and obs.probed


async def test_three_consecutive_refusals_stop_recon():
    gov = FakeGovern(script={n: refuse for n in range(3, 100)})  # call 1 = bind; lab gone after the root
    client, rec, _ = make(govern=gov)
    obs = await observe(TARGET, client)
    assert len(rec.requests) == 1 and len(gov.calls) == 5           # bind + root + 3 refused, then stop
    assert "stopping" in obs.refused[-1]["reason"]
