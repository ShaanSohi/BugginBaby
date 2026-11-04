"""LabClient — the ONLY code in BugginBaby that sends traffic to a lab target.

Hard invariant (CHAT_REFERENCE §19, Option 1):
  * every get() re-runs the governor (never caches a Decision);
  * it dials ONLY Decision.endpoint, and only if that endpoint really is the loopback
    gateway (re-checked here, even when the governor says LAB);
  * the underlying connection refuses any request not authorized inside the current get()
    call, so nothing can dial around get();
  * proxy environment variables are ignored (a proxy mount would bypass the guard);
  * redirects are never followed — a Location is just data for the caller to re-govern.
Per-target (CHAT_REFERENCE §22, carry-forward #1): a client is BOUND to one target. At bind
time it looks up that target's gateway port independently of the governor's endpoint
construction (reverse lookup in the live route table) and pins it; every get() must be for the
bound target and must dial exactly 127.0.0.1:<pinned port>, even when the governor says LAB.
GET only: ideators observe; write verbs don't exist here (capability absence).
Synchronous by design: async callers use asyncio.to_thread(client.get, url).
"""
import threading
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from bugginbaby import governor as _governor
from bugginbaby.config import load_settings
from bugginbaby.governor import Decision, Mode
from bugginbaby.lab import LOOPBACK, gateway_port_for, inspect_labnet


class Refused(Exception):
    def __init__(self, reason: str, decision: Decision | None = None):
        super().__init__(reason)
        self.reason = reason
        self.decision = decision


@dataclass(frozen=True)
class LabResponse:
    target_url: str    # what was asked for (target space)
    endpoint: str      # what was actually dialled (always the loopback gateway)
    status: int | None  # None when the request failed at the network level (see error)
    headers: dict[str, str]
    body: str
    truncated: bool
    elapsed_ms: float
    error: str | None = None  # network failure (timeout, reset...): a recorded result, not a crash


def _check_loopback(endpoint: str) -> None:
    parts = urlsplit(endpoint)
    port = parts.port  # ValueError on garbage -> caller refuses
    if (parts.scheme not in ("http", "https") or port is None
            or parts.netloc != f"{LOOPBACK}:{port}"          # exact: no userinfo, no names, no other IP
            or any(c in endpoint for c in "\\@ \t\r\n")):
        raise ValueError(f"endpoint {endpoint!r} is not the loopback gateway")


def _live_routes(ip, port) -> int | None:
    """Independent of the governor's endpoint construction: reverse lookup in the live route table."""
    labnet = inspect_labnet(load_settings().lab_network)
    return gateway_port_for(labnet, ip, port) if labnet else None


class _Guard(httpx.BaseTransport):
    """Sits under the httpx client: only the request authorized by the current get() passes."""
    def __init__(self, inner: httpx.BaseTransport, owner: "LabClient"):
        self._inner = inner
        self._owner = owner

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        permit = self._owner._permit
        self._owner._permit = None  # one-shot, consumed even if this request is refused
        if permit is None or request.method != "GET" or request.url != permit:
            raise Refused(f"unauthorized request {request.method} {request.url} (not issued by get())")
        return self._inner.handle_request(request)

    def close(self) -> None:
        self._inner.close()


class LabClient:
    def __init__(self, target_url: str, *, govern=_governor.govern, routes=_live_routes,
                 transport: httpx.BaseTransport | None = None,
                 timeout: float = 10.0, max_bytes: int = 2_000_000):
        bind = govern(target_url)
        if bind.mode is not Mode.LAB or bind.endpoint is None or bind.port is None:
            raise Refused(f"cannot bind to {target_url!r}: {bind.reason}", bind)
        pinned = routes(bind.ip, bind.port)
        if pinned is None:
            raise Refused(f"no unique gateway route to {bind.ip}:{bind.port}", bind)
        if urlsplit(bind.endpoint).port != pinned:  # two independent derivations must agree
            raise Refused(f"governor endpoint {bind.endpoint} and route table (port {pinned}) disagree", bind)
        self._bound = (bind.ip, bind.port)
        self._pinned = pinned
        self._govern = govern
        self._max_bytes = max_bytes
        self._permit: httpx.URL | None = None
        self._lock = threading.Lock()
        self._http = httpx.Client(
            transport=_Guard(transport or httpx.HTTPTransport(), self),
            trust_env=False,         # no proxy mounts, no netrc: traffic goes only where we say
            follow_redirects=False,
            timeout=timeout,
        )

    def get(self, target_url: str) -> LabResponse:
        decision = self._govern(target_url)  # every call, never cached
        if decision.mode is not Mode.LAB or decision.endpoint is None:
            raise Refused(f"governor: {decision.reason}" if decision.mode is not Mode.LAB
                          else "governor gave no endpoint to dial", decision)
        try:
            _check_loopback(decision.endpoint)
        except ValueError as e:
            raise Refused(str(e), decision) from None
        if (decision.ip, decision.port) != self._bound:
            raise Refused(f"{decision.ip}:{decision.port} is not this client's target "
                          f"({self._bound[0]}:{self._bound[1]})", decision)
        if urlsplit(decision.endpoint).port != self._pinned:
            raise Refused(f"endpoint {decision.endpoint} is not this target's gateway port {self._pinned}", decision)

        with self._lock:
            self._permit = httpx.URL(decision.endpoint)
            start = time.perf_counter()
            status, headers, chunks, size, truncated, error = None, {}, [], 0, False, None
            try:
                with self._http.stream("GET", self._permit, follow_redirects=False) as r:
                    status, headers = r.status_code, {k.lower(): v for k, v in r.headers.items()}
                    for chunk in r.iter_bytes():
                        if size + len(chunk) > self._max_bytes:
                            chunks.append(chunk[: self._max_bytes - size])
                            truncated = True
                            break
                        chunks.append(chunk)
                        size += len(chunk)
            except httpx.HTTPError as e:  # network-level failure; Refused (guard) is NOT an HTTPError
                error = f"{type(e).__name__}: {e}"
            finally:
                self._permit = None
            elapsed_ms = (time.perf_counter() - start) * 1000

        return LabResponse(
            target_url=decision.url or target_url, endpoint=decision.endpoint, status=status,
            headers=headers, body=b"".join(chunks).decode("utf-8", errors="replace"),
            truncated=truncated, elapsed_ms=elapsed_ms, error=error,
        )

    def close(self) -> None:
        self._http.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
