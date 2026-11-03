"""Shared test fakes: a governor stand-in and a recording transport."""
from ipaddress import IPv4Address

import httpx

from bugginbaby.governor import Decision, Mode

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
