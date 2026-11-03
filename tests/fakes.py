"""Shared test fakes: a governor stand-in, the matching route table, and a recording transport."""
from ipaddress import IPv4Address

import httpx

from bugginbaby.governor import Decision, Mode

IP = IPv4Address("172.30.0.10")       # juice-shop: service port 3000, gateway port 3000
DECOY = IPv4Address("172.30.0.20")    # decoy: service port 80, gateway port 3001
TARGET = "http://172.30.0.10:3000/"
DECOY_TARGET = "http://172.30.0.20:80/"
_LAB = {"http://172.30.0.10:3000": (IP, 3000, 3000), "http://172.30.0.20:80": (DECOY, 80, 3001)}


def lab(target, endpoint, ip=IP, port=3000):
    return Decision(Mode.LAB, target, ip, "lab", url=target, endpoint=endpoint, port=port)


def refuse(target):
    return Decision(Mode.REFUSE, target, None, "refused for test")


def routes(ip, port):
    """The route table as LabClient's independent lookup sees it: (ip, port) -> gateway port."""
    return {(IP, 3000): 3000, (DECOY, 80): 3001}.get((ip, port))


class FakeGovern:
    """Maps each lab target to its own loopback gateway port like the real governor; counts calls.
    `script` lets a test override the Decision for the Nth call (call 1 is the client's bind)."""
    def __init__(self, script=None):
        self.calls = []
        self.script = script or {}

    def __call__(self, target):
        self.calls.append(target)
        n = len(self.calls)
        if n in self.script:
            return self.script[n](target)
        for prefix, (ip, port, gw) in _LAB.items():
            if target == prefix or target.startswith(prefix + "/"):
                return lab(target, f"http://127.0.0.1:{gw}" + (target[len(prefix):] or "/"), ip, port)
        return refuse(target)


class Recorder:
    """Inner transport: records every request that actually reaches the wire."""
    def __init__(self, respond=None):
        self.requests = []
        self.respond = respond or (lambda req: httpx.Response(200, text="ok"))

    def __call__(self, request):
        self.requests.append(request)
        return self.respond(request)
