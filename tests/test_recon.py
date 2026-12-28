from urllib.parse import urljoin

import httpx
import pytest

from bugginbaby.labclient import LabClient, Refused
from bugginbaby.recon import SEED_PATHS, evidence_line, is_spa_shell, observe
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
    assert list(probed)[0] == "/ftp"  # sensitive seed paths are probed first (/ftp is the first seed)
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


# --- D3: evidence_line is defensive about a probe entry missing a key (contract) -------------------

@pytest.mark.parametrize("entry", [{}, {"status": 200}, {"path": "/x"}, {"path": "/x", "status": None}])
def test_evidence_line_tolerates_missing_keys(entry):
    """D3: evidence_line must not KeyError on a probe dict missing 'path'/'status'. Latent today
    (observe always sets both), but the single source of truth for what reaches the judges should
    never crash on a malformed entry — it degrades to a truthful, bounded line instead."""
    line = evidence_line(entry)                      # no KeyError
    assert line.startswith("GET ") and "->" in line


# --- D4: sensitive seed paths are probed BEFORE robots-Disallow paths (no starvation) --------------

async def test_seed_paths_probed_before_disallow_on_a_tight_budget():
    """D4: a many-Disallow target on a tight --max-requests must not starve the sensitive-seed
    discovery Lever A relies on. With the seeds probed first, /ftp (the first seed) is reached even
    when the robots Disallow list would otherwise consume the whole probe budget."""
    many = "User-agent: *\n" + "".join(f"Disallow: /noise{i}\n" for i in range(1, 9))  # 8 non-seed disallows
    client, rec, _ = make({"/robots.txt": lambda: httpx.Response(200, text=many)})
    # root + 2 scripts + robots = 4 fixed requests; budget 6 leaves exactly 2 probe slots.
    obs = await observe(TARGET, client, max_requests=6)
    probed = [p["path"] for p in obs.probed]
    assert SEED_PATHS[0] in probed                                 # the first sensitive seed survived the tight budget
    assert not any(p.startswith("/noise") for p in probed)         # the disallow noise did not crowd it out


# --- SPA-shell oracle: a 200 echoing the app shell is NOT a real resource -------------------------

def test_is_spa_shell_classifies_echoed_shell_but_not_real_content():
    """The oracle (clean unit test): an echoed app shell matches the root fingerprint; a real directory
    listing (its own title, no app scripts) and a JSON body do not."""
    assert is_spa_shell(INDEX, INDEX) is True
    ftp_listing = "<html><head><title>listing directory /ftp</title></head><body><a>backup.bak</a></body></html>"
    assert is_spa_shell(ftp_listing, INDEX) is False
    assert is_spa_shell('{"status":"ok","data":[]}', INDEX) is False      # no fingerprint -> not a shell


async def test_recon_flags_a_spa_shell_200_but_not_a_real_200():
    """An unknown route that echoes the SPA shell (200 + index.html) is flagged shell=True, so a bare 200
    is not mistaken for a real resource; the genuine /ftp listing is NOT flagged."""
    client, _, _ = make({"/metrics": lambda: httpx.Response(200, text=INDEX)})   # unknown route echoes the shell
    obs = await observe(TARGET, client)
    by = {p["path"]: p for p in obs.probed}
    assert by["/metrics"].get("shell") is True        # echoed app shell -> flagged not-real
    assert not by["/ftp"].get("shell")                # the real /ftp directory listing is a genuine 200


# --- generic recon: the seed wordlist is target-agnostic (Objective 1) -----------------------------

async def test_recon_probes_general_target_agnostic_paths():
    """The seed wordlist is GENERAL (common across web apps/APIs), not tuned to one target: paths like
    /.env and /backup -- which a Juice-Shop-specific list would never include -- are probed on ANY target,
    and the old Juice-Shop-only seeds are gone (JS /ftp discovery now rides robots-Disallow + listing-follow)."""
    routes = {
        "/.env": lambda: httpx.Response(200, text="SECRET_KEY=abc", headers={"content-type": "text/plain"}),
        "/backup": lambda: httpx.Response(200, text="<html><head><title>idx</title></head><body>x</body></html>",
                                          headers={"content-type": "text/html"}),
    }
    client, _, _ = make(routes)
    probed = {p["path"] for p in (await observe(TARGET, client, max_requests=25)).probed}
    assert "/.env" in probed and "/backup" in probed           # general paths are probed on any target
    assert not any(j in SEED_PATHS for j in ("/encryptionkeys", "/rest/admin/application-version", "/redirect"))


# --- directory-listing enumeration: a real 200 listing links its files; recon fetches each ---------

# A genuine serve-index listing: own <title>, file links RELATIVE TO ROOT ("ftp/<name>", as Juice Shop
# serves them). Neither listed file is a SEED_PATH, so reaching them proves enumeration, not seeding.
FTP_LISTING = ("<!DOCTYPE html><html><head><title>listing directory /ftp</title></head><body>"
               "<ul id='files'>"
               "<li><a href='ftp/acquisitions.md'>acquisitions.md</a></li>"
               "<li><a href='ftp/announcement.md'>announcement.md</a></li>"
               "</ul></body></html>")


async def test_recon_enumerates_a_directory_listing_to_reach_a_confidential_file():
    """A genuine 200 directory listing links the files it exposes. recon follows those links and fetches
    each, so a confidential file the listing reveals (acquisitions.md -- NOT a seed path) surfaces to the
    ideators GENERICALLY, parsed from the listing, never a hardcoded filename."""
    routes = {
        "/ftp": lambda: httpx.Response(200, text=FTP_LISTING, headers={"content-type": "text/html"}),
        "/ftp/acquisitions.md": lambda: httpx.Response(
            200, text="# Planned Acquisitions\nThis document is confidential! Do not distribute!",
            headers={"content-type": "text/markdown"}),
        "/ftp/announcement.md": lambda: httpx.Response(
            200, text="# Announcement\npublic news", headers={"content-type": "text/markdown"}),
    }
    client, _, _ = make(routes)
    obs = await observe(TARGET, client)
    probed = {p["path"]: p for p in obs.probed}
    assert "/ftp/acquisitions.md" in probed                        # the listed file was fetched...
    assert probed["/ftp/acquisitions.md"]["status"] == 200         # ...as a real 200...
    assert "Planned Acquisitions" in probed["/ftp/acquisitions.md"]["snippet"]   # ...with its confidential body
    assert "/ftp/announcement.md" in probed                        # every file the listing names, not just one


async def test_recon_listing_enumeration_is_bounded_same_origin_and_skips_shells():
    """Enumeration never becomes an open crawler: off-origin links in a listing are logged not fetched,
    only child subpaths of the listed dir are followed, and a 200 that is merely the SPA shell (its links
    are app nav, not a listing) is NOT enumerated."""
    listing = ("<!DOCTYPE html><html><head><title>listing directory /ftp</title></head><body>"
               "<a href='ftp/secret.md'>secret.md</a>"
               "<a href='http://evil.invalid/x'>offsite</a>"           # off-origin: must NOT be fetched
               "<a href='/login'>parent nav</a>"                       # not a child subpath of /ftp
               "</body></html>")
    routes = {
        "/ftp": lambda: httpx.Response(200, text=listing, headers={"content-type": "text/html"}),
        "/ftp/secret.md": lambda: httpx.Response(200, text="secret", headers={"content-type": "text/markdown"}),
        "/metrics": lambda: httpx.Response(200, text=INDEX),            # echoes the SPA shell
    }
    client, rec, gov = make(routes)
    obs = await observe(TARGET, client)
    probed = {p["path"] for p in obs.probed}
    assert "/ftp/secret.md" in probed                                  # the real child was followed
    assert all(q.url.host == "127.0.0.1" for q in rec.requests)        # nothing off-origin ever dialed
    assert not any("evil" in c for c in gov.calls)                     # off-origin not even governed
    assert "http://evil.invalid/x" in {r["url"] for r in obs.refused}  # it was logged instead
    assert "/login" not in probed                                      # a non-child nav link is not enumerated
