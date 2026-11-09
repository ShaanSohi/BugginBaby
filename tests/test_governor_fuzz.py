"""Adversarial fuzzing of the governor's target parser (hardening 2026-11-05).

The parser is the single policy gate: a string that smuggles a non-canonical
authority past it, or crashes it, is a real security defect. test_governor.py
already covers userinfo/decimal/octal/hex/backslash/%40/tab tricks; this file
piles on the classes it does NOT: embedded newlines and CR (the classic
`$`-matches-before-newline bypass), NUL and other C0 control bytes, Unicode and
fullwidth digits (re.ASCII must refuse them), and a ReDoS / pathological-length
guard. Every one must be REFUSED, never classified LAB. A green run here is the
intended result: it proves the gate holds.
"""
import time
from ipaddress import IPv4Address, IPv4Network

import pytest

from bugginbaby.governor import Mode, decide
from bugginbaby.config import Settings
from bugginbaby.lab import LabNet, LabTarget

SETTINGS = Settings(lab_subnet=IPv4Network("172.30.0.0/24"), lab_network="labnet")
JUICE = IPv4Address("172.30.0.10")
LABNET = LabNet(subnet=IPv4Network("172.30.0.0/24"), internal=True,
                targets={JUICE: LabTarget(port=3000, gateway_port=3000)},
                routes={3000: (JUICE, 3000)})


def _refused(target):
    d = decide(target, SETTINGS, LABNET)
    return d.mode is Mode.REFUSE and d.url is None


# A labnet IP wrapped in newline/CR/NUL/other control bytes: differential clients
# (curl, urlsplit, WHATWG) disagree on where the host ends, so none may be LAB.
_CONTROL = [
    "172.30.0.10\n", "172.30.0.10\r", "172.30.0.10\r\n", "\n172.30.0.10", "172.30.0\n.10",
    "http://172.30.0.10/\n", "http://172.30.0.10\n/", "http://172.30.0.10:3000\n",
    "http://172.30.0.10\r\n", "http://172.30.0.10\nHost: evil", "http://172.30.0.10/\r\nX: y",
    "172.30.0.10\x00", "172.30.0.10\x00.evil.com", "http://172.30.0.10\x00/",
    "http://172.30.0.10\x00.evil.com/", "http://172.30.0.10/\x00",
    "http://172.30.0.10\x07/", "http://172.30.0.10\x1b[0m/", "172.30.0.10\x0b", "172.30.0.10\x0c",
    "http://172.30.0.10\x85/",  # NEL, a Unicode newline some parsers honour
]


@pytest.mark.parametrize("target", _CONTROL)
def test_control_bytes_are_refused(target):
    assert _refused(target), f"control-byte target slipped past the gate: {target!r}"


# Unicode and fullwidth digits/dots: int() and some IP parsers accept them, but
# re.ASCII [0-9.] must not, so these never reach IPv4Address as a labnet host.
_UNICODE = [
    "１７２.30.0.10",          # fullwidth 172
    "172．30．0．10",          # fullwidth dots
    "http://１７２.30.0.10/",
    "١٧٢.30.0.10",          # Arabic-Indic digits for 172
    "http://172.30.0.10⁄/",           # fraction slash, not '/'
    "①72.30.0.10",                          # circled digit
]


@pytest.mark.parametrize("target", _UNICODE)
def test_unicode_and_fullwidth_digits_are_refused(target):
    assert _refused(target), f"non-ASCII digit target slipped past the gate: {target!r}"


def test_pathological_length_is_bounded_and_refused():
    """A very long dotted string must not hang the parser (no catastrophic
    backtracking) and must be refused, not accepted as some IP."""
    nasty = "http://" + "1." * 200_000 + "1/"
    t0 = time.perf_counter()
    ok = _refused(nasty)
    assert time.perf_counter() - t0 < 2.0, "parser took too long on a long input (possible ReDoS)"
    assert ok, "a 200k-octet pseudo-IP was not refused"


def test_wrapping_a_real_ip_in_junk_never_classifies_lab():
    """Deterministic fuzz: the labnet IP smuggled inside junk, with any prefix,
    suffix or separator that is not the exact canonical form, must be refused."""
    ip = "172.30.0.10"
    affixes = ["", "/", " ", "\t", "\\", "@", "#", "?", "%40", "\n", "\x00", "evil.com", ".", ":", "x"]
    for pre in affixes:
        for post in affixes:
            cand = f"http://{pre}{ip}{post}"
            if pre == "" and post in ("", "/"):
                continue  # these two ARE the canonical/near-canonical accepted forms
            d = decide(cand, SETTINGS, LABNET)
            assert d.mode is Mode.REFUSE, f"junk-wrapped IP classified LAB: {cand!r}"


def test_canonical_forms_still_pass():
    """Guard against over-tightening: the real, exact forms must remain LAB."""
    for good in ("172.30.0.10", "http://172.30.0.10:3000/", "http://172.30.0.10:3000/rest/x?q=1"):
        assert decide(good, SETTINGS, LABNET).mode is Mode.LAB, f"canonical form was refused: {good!r}"
