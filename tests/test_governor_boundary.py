"""Governor / LabClient boundary under dial-evasion pressure (long-run Phase 3, test 8).

The governor is DEFAULT-DENY. Every dial-evasion below classifies REFUSE: userinfo confusion (the real host
is not the loopback), non-loopback / external addresses, hostnames (not the literal loopback IP), alternate
IP encodings (decimal / hex), IPv6 loopback, a loopback-suffix trick, and the raw loopback gateway address
itself (which is the DIAL endpoint, not a classifiable target). A non-lab target cannot even bind a
LabClient. Only the real lab target is LAB, and it dials the LOOPBACK GATEWAY -- never the lab IP directly.
(Redirects-not-followed and cross-target refusal are already covered in test_labclient*.) These refusals are
network-free: each fails the loopback/parse check before any gateway route probe.
"""
import pytest

from bugginbaby.governor import Mode, govern
from bugginbaby.labclient import LabClient, Refused

REFUSED_VECTORS = [
    "http://127.0.0.1:3000@evil.com/",       # userinfo confusion: the real host is evil.com
    "http://evil.com@127.0.0.1:3000/",        # userinfo user=evil.com
    "http://user:pass@127.0.0.1:3000/",       # userinfo present
    "http://10.0.0.1:3000/",                  # non-loopback private
    "http://8.8.8.8/",                        # external
    "http://localhost:3000/",                 # a hostname, not the literal loopback IP
    "http://127.0.0.1.evil.com/",             # loopback-suffix trick
    "http://2130706433/",                     # decimal-encoded 127.0.0.1
    "http://0x7f000001/",                     # hex-encoded 127.0.0.1
    "http://[::1]:3000/",                     # IPv6 loopback
    "http://127.0.0.1:3000/",                 # the loopback gateway address itself (not a lab target)
]


@pytest.mark.parametrize("target", REFUSED_VECTORS)
def test_governor_refuses_dial_evasions(target):
    assert govern(target).mode is Mode.REFUSE


@pytest.mark.parametrize("target", REFUSED_VECTORS)
def test_labclient_cannot_bind_a_non_lab_target(target):
    with pytest.raises(Refused):
        LabClient(target)


@pytest.mark.live
def test_lab_target_when_governed_dials_only_the_loopback_gateway():
    d = govern("http://172.30.0.10:3000/")
    assert d.mode is Mode.LAB                                 # needs the gateway up (docker)
    assert d.endpoint and d.endpoint.startswith("http://127.0.0.1:")
    assert "172.30." not in d.endpoint                        # the lab IP is NEVER the dial address
