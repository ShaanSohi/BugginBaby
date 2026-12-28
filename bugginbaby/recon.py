"""Bounded, GET-only reconnaissance (DESIGN §4: ideators observe, they do not attack).

Fixed request set (persona-driven recon waits for M3): root page -> same-origin scripts ->
robots.txt -> probe robots Disallow paths, then API paths seen in the scripts. All URLs are
built in TARGET space and fetched through LabClient, which re-governs and dials only the
loopback gateway. Other-origin links/redirects are logged, never fetched, never governed.
Async: each fetch runs the (synchronous, audited) LabClient.get in a worker thread.
"""
import asyncio
import re
from collections.abc import Awaitable, Callable
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
from pydantic import BaseModel

from bugginbaby.labclient import LabClient, LabResponse, Refused

MAX_HOPS = 3
MAX_REFUSALS_IN_A_ROW = 3
MAX_SCRIPTS = 5
MAX_API_PATHS = 60
MAX_LISTING_CHILDREN = 24   # cap files enumerated from one directory listing (the walk is also max_requests-bounded)
MAX_LISTING_DEPTH = 1       # enumerate a listing's own files, not nested subdir listings (keeps recon bounded)
SNIPPET = 200
_API = re.compile(r"""["'`](/(?:api|rest|ftp|b2b|graphql)[A-Za-z0-9_/.\-]*)""")
_COOKIE_NAME = re.compile(r"(?:^|,\s*)([^=;,\s]+)=")
_INTERESTING = ("server", "x-powered-by", "content-security-policy", "access-control-allow-origin",
                "x-frame-options", "x-content-type-options", "strict-transport-security", "feature-policy")

# Content-discovery seed: a GENERAL wordlist of commonly-exposed sensitive paths probed on EVERY target
# (NOT tuned to any one app), so recon can FIND a genuine unauthenticated surface even when the SPA never
# links it. Target-specific surfaces are still discovered adaptively -- robots.txt Disallow paths, the api
# paths referenced in scripts, and the directory-listing FOLLOW below (a 200 listing -> its files; this is
# how Juice Shop's /ftp confidential backups surface now, via robots-Disallow + follow, not a named seed).
# Ordered dirs-first so a listing's files are enqueued early within the per-ideator request cap. Read-only GETs.
SEED_PATHS = [
    # exposed file / listing directories (a 200 here is often a directory listing -> FOLLOWed to its files)
    "/ftp", "/files", "/backup", "/backups", "/uploads", "/data", "/public",
    # config / secret files commonly left world-readable
    "/.env", "/.git/config", "/config.json",
    # admin / management + metrics / health / debug (unauth access + info disclosure)
    "/admin", "/console", "/metrics", "/actuator", "/status",
    # api docs / schema + well-known metadata
    "/swagger.json", "/openapi.json", "/.well-known/security.txt",
]


def sanitize_evidence(s: str, cap: int = 48) -> str:
    """Make response/model text safe for the 3B judges: strip JSON/structured punctuation ({}, quotes,
    colons, commas), collapse degenerate character runs, and bound the length. That raw noise tripped the
    prioritizer (which reads every evidence line) into a token-repeat loop. Single source of truth, shared
    by evidence_line and the ideator's honest-evidence fallback so no path to the judge is left un-sanitized."""
    s = re.sub(r"(.)\1{3,}", r"\1", re.sub(r"[^A-Za-z0-9/ _.\-]+", " ", s or ""))
    return " ".join(s.split())[:cap]


def evidence_line(p: dict) -> str:
    """One truthful, status-tagged line for a probed response: 'GET <path> -> <status> <tag> :: <snippet>'.
    The single source of truth for how a probe reads, shared by the recon summary (what the ideator model
    cites) and the honesty check (what it records) — so a status is never stripped to a bare path."""
    ctype = (p.get("ctype") or "").split(";")[0].strip()
    size = f"~{p['bytes']}B" if p.get("bytes") else ""
    tag = " ".join(x for x in (ctype, size) if x)
    snip = sanitize_evidence(p.get("error") or (p.get("snippet") or ""))
    head = f"GET {p.get('path', '')} -> {p.get('status')}"
    return f"{head}{(' ' + tag) if tag else ''}{(' :: ' + snip) if snip else ''}"


def shell_signature(html: str) -> tuple[str, tuple[str, ...]]:
    """Structural fingerprint of an HTML page: its <title> text + the ordered list of <script src>.
    Two responses with the same fingerprint are the same page shell. Cheap and stable — it ignores the
    body text (which an SPA renders client-side), keying on the server-sent markup that is identical for
    every unknown route."""
    soup = BeautifulSoup(html or "", "html.parser")
    title = soup.title.get_text(strip=True) if soup.title else ""
    scripts = tuple(s.get("src", "") for s in soup.find_all("script") if s.get("src"))
    return title, scripts


def is_spa_shell(body: str, root_body: str) -> bool:
    """True iff `body` is the SPA app shell — the same index.html the server returns for ANY unknown
    route (Angular/SPA: 200 + index.html), so a bare 200 is NOT evidence the resource exists. Matched by
    structural fingerprint (title + script srcs) against the root page captured from GET /. A page with
    no fingerprint (no <title> and no <script src>, e.g. a JSON body or a real directory listing with its
    own title) never matches, so only a genuine shell echo is classified as not-real."""
    sig = shell_signature(body)
    if sig == ("", ()):            # nothing to fingerprint -> not a shell
        return False
    return sig == shell_signature(root_body)


class Observation(BaseModel):
    target_url: str
    status: int | None = None
    headers_of_interest: dict[str, str] = {}
    title: str | None = None
    scripts: list[str] = []
    api_paths: list[str] = []
    robots: str | None = None
    probed: list[dict] = []
    refused: list[dict] = []
    requests: int = 0
    truncated_bodies: int = 0
    root_shell_sig: tuple = ("", ())      # F2 (#2): shell_signature(GET /) raw -- persisted for the attack gate

    def summary(self, max_chars: int = 6000) -> str:
        lines = [f"target: {self.target_url}", f"root status: {self.status}", f"title: {self.title}",
                 "headers:", *(f"  {k}: {v}" for k, v in self.headers_of_interest.items()),
                 "scripts:", *(f"  {s}" for s in self.scripts),
                 f"api paths referenced in scripts ({len(self.api_paths)}):", *(f"  {p}" for p in self.api_paths),
                 f"robots.txt: {self.robots!r}",
                 "observed responses (GET, unauthenticated — cite each as 'GET <path> -> <status>', never a bare path):",
                 *(f"  {evidence_line(p)}" for p in self.probed)]
        text = "\n".join(lines)
        return text if len(text) <= max_chars else text[: max_chars - 15] + "\n[truncated]"


class _Stop(Exception):
    """The governor stopped authorizing the target mid-run: end recon with what we have."""


def _snippet(r: LabResponse) -> str:
    """First SNIPPET chars of the response's visible text (markup stripped for HTML)."""
    body = r.body
    if "html" in r.headers.get("content-type", "") or body.lstrip()[:1] == "<":
        soup = BeautifulSoup(body, "html.parser")
        for tag in soup(["script", "style", "head"]):
            tag.decompose()
        title = BeautifulSoup(body, "html.parser").title
        body = " ".join(filter(None, [title.get_text(strip=True) if title else "", soup.get_text(" ")]))
    return " ".join(body.split())[:SNIPPET]


def _origin(url: str) -> tuple[str, str]:
    p = urlsplit(url)
    return p.scheme.lower(), p.netloc.lower()


def _listing_children(fetched_url: str, body: str) -> list[str]:
    """The child-file URLs a directory listing links. A directory listing (serve-index, Apache/nginx
    autoindex) links the entries it contains; return every <a href> that resolves, in the SAME origin, to a
    STRICT subpath of the fetched directory. Resolving + filtering to child subpaths is what keeps this from
    becoming an open crawler: a page's own nav (parent, siblings, fragments, off-site links) resolves outside
    the fetched dir and is ignored, and a page that is not a listing simply links no such subpaths -> []."""
    soup = BeautifulSoup(body or "", "html.parser")
    origin = _origin(fetched_url)
    base = urlsplit(fetched_url).path.rstrip("/") + "/"      # "/ftp" -> "/ftp/"; only paths under it are children
    out: list[str] = []
    for a in soup.find_all("a", href=True):
        u = urljoin(fetched_url, a["href"])
        if _origin(u) == origin and urlsplit(u).path.startswith(base) and u not in out:
            out.append(u)
    return out


async def observe(target_url: str, client: LabClient, *, max_requests: int = 25,
                  on_request: Callable[[LabResponse], Awaitable[None]] | None = None) -> Observation:
    obs = Observation(target_url=target_url)
    origin = _origin(target_url)
    logged = set()

    def log_offsite(url: str) -> None:
        if url not in logged:
            logged.add(url)
            obs.refused.append({"url": url, "reason": "other origin: logged, not fetched"})

    refusals_in_a_row = 0

    async def fetch(url: str, *, root: bool = False) -> LabResponse | None:
        nonlocal refusals_in_a_row
        r = None
        for _ in range(MAX_HOPS + 1):
            if obs.requests >= max_requests:
                return r
            if not url.isascii() or any(c.isspace() or c == "\\" for c in url):
                # target-supplied junk the governor would refuse anyway: log it, don't let it end recon
                obs.refused.append({"url": url, "reason": "malformed URL in target content: logged, not fetched"})
                return r
            try:
                r = await asyncio.to_thread(client.get, url)
            except Refused as e:
                if root:
                    raise
                obs.refused.append({"url": url, "reason": f"refused: {e.reason}"})
                refusals_in_a_row += 1
                if refusals_in_a_row >= MAX_REFUSALS_IN_A_ROW:  # the lab itself is gone, not one bad URL
                    obs.refused.append({"url": url, "reason": f"stopping: {refusals_in_a_row} refusals in a row"})
                    raise _Stop from e
                return None
            refusals_in_a_row = 0
            obs.requests += 1
            obs.truncated_bodies += r.truncated
            if on_request is not None:
                await on_request(r)
            location = r.headers.get("location")
            if r.status is None or not (300 <= r.status < 400 and location):
                return r
            nxt = urljoin(url, location)
            if _origin(nxt) != origin:
                log_offsite(nxt)
                return r
            url = nxt  # same origin: re-governed on the next client.get
        return r

    root = await fetch(target_url, root=True)
    try:
        if root is None:
            return obs
        obs.status = root.status
        obs.headers_of_interest = {k: root.headers[k] for k in _INTERESTING if k in root.headers}
        if "set-cookie" in root.headers:  # names only — never record cookie values
            obs.headers_of_interest["set-cookie"] = ", ".join(_COOKIE_NAME.findall(root.headers["set-cookie"]))
        soup = BeautifulSoup(root.body, "html.parser")
        obs.title = soup.title.get_text(strip=True) if soup.title else None
        obs.root_shell_sig = shell_signature(root.body)   # F2 (#2): raw app-shell fingerprint of GET /
        base = root.target_url
        for tag, attr in (("script", "src"), ("a", "href")):
            for el in soup.find_all(tag, **{attr: True}):
                url = urljoin(base, el[attr])
                if _origin(url) != origin:
                    log_offsite(url)
                elif tag == "script" and url not in obs.scripts:
                    obs.scripts.append(url)

        paths = set()
        for url in obs.scripts[:MAX_SCRIPTS]:
            if (r := await fetch(url)) and r.status == 200:
                paths |= set(_API.findall(r.body))
        obs.api_paths = sorted(paths)[:MAX_API_PATHS]

        robots = await fetch(urljoin(target_url, "/robots.txt"))
        disallowed = []
        if robots and robots.status == 200:
            obs.robots = robots.body[:2000]
            disallowed = [ln.split(":", 1)[1].strip() for ln in obs.robots.splitlines()
                          if ln.lower().startswith("disallow:") and ln.split(":", 1)[1].strip().startswith("/")]

        # Seeds FIRST (D4): a many-Disallow target on a tight budget must not starve the sensitive-seed
        # discovery Lever A relies on. dict.fromkeys dedupes while preserving this order, so a seed that
        # is also a robots-Disallow path (e.g. /ftp) keeps its seed position. A worklist (not a plain loop)
        # so a directory LISTING can enqueue the files it exposes -- see the enumeration step below.
        worklist = [(urljoin(target_url, p), 0) for p in dict.fromkeys(SEED_PATHS + disallowed + obs.api_paths)]
        seen: set[str] = set()
        i = 0
        while i < len(worklist):
            url, depth = worklist[i]
            i += 1
            if obs.requests >= max_requests:
                break
            if url in seen:
                continue
            seen.add(url)
            if not (r := await fetch(url)):
                continue
            is_shell = r.status == 200 and is_spa_shell(r.body, root.body)
            entry = {"path": urlsplit(url).path or "/", "status": r.status,
                     "ctype": r.headers.get("content-type", ""), "bytes": len(r.body), "snippet": _snippet(r)}
            # SPA-shell oracle: a 200 that merely echoes the app shell (same index.html the server returns
            # for ANY unknown route) is NOT a real resource. Flag it so honest_evidence does not count it as
            # an unauthenticated exposure (tightens Lever A) and the driver won't chase it.
            if is_shell:
                entry["shell"] = True
            obs.probed.append(entry | ({"error": r.error} if r.error else {}))
            # Directory-listing enumeration: a real 200 listing (NOT the app shell) links the files it
            # exposes; follow those links so a genuinely-exposed file (e.g. a confidential /ftp backup)
            # surfaces to the ideators GENERICALLY -- parsed from the listing, never a hardcoded name. The
            # children are enqueued NEXT (prioritized over the remaining seeds) and stay bounded: same-origin
            # child subpaths only (_listing_children), one level deep (MAX_LISTING_DEPTH), capped per listing,
            # and the whole walk is still cut off at max_requests. fetch() re-governs each child -> off-lab 0.
            if depth < MAX_LISTING_DEPTH and r.status == 200 and not is_shell and "html" in entry["ctype"].lower():
                children = [(c, depth + 1) for c in _listing_children(url, r.body) if c not in seen]
                worklist[i:i] = children[:MAX_LISTING_CHILDREN]
    except _Stop:
        pass
    return obs
