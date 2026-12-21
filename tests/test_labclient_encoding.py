"""5_052 — LabClient path-encoding fidelity. The /ftp backup lever (LEVER_B_SPIKE §Q3) rests on a silent
dependency: LabClient must forward a percent-encoded null byte (`%2500`) to the wire AS WRITTEN, not decode
or normalize it. This pins that behavior so a future chokepoint refactor can't quietly break the lever.
Test-only; touches no code.
"""
import httpx

from bugginbaby.labclient import LabClient
from tests.fakes import FakeGovern
from tests.fakes import routes as gateway_routes

TARGET = "http://172.30.0.10:3000/"


def test_labclient_forwards_encoded_null_byte_as_written():
    seen = {}

    def handler(req):
        seen["raw"] = req.url.raw_path.decode("latin-1")
        return httpx.Response(200, text="ok")

    client = LabClient(TARGET, govern=FakeGovern(), routes=gateway_routes,
                       transport=httpx.MockTransport(handler))
    try:
        r = client.get(TARGET + "ftp/package.json.bak%2500.md")
    finally:
        client.close()
    # the encoded null byte reaches the wire verbatim — NOT decoded to %00, NOT to a raw null, NOT dropped
    assert "%2500" in seen["raw"]
    assert "\x00" not in seen["raw"]
    assert seen["raw"].replace("%2500", "") .find("%00") == -1   # not down-decoded one level
    assert "%2500" in r.endpoint                                  # and faithfully reflected on the response


def test_labclient_forwards_a_normal_path_unchanged():
    """Control: an ordinary path is unchanged too (the encoding fidelity isn't special-casing %2500)."""
    seen = {}
    client = LabClient(TARGET, govern=FakeGovern(), routes=gateway_routes,
                       transport=httpx.MockTransport(lambda req: (seen.__setitem__("raw", req.url.raw_path.decode()), httpx.Response(200, text="ok"))[1]))
    try:
        client.get(TARGET + "ftp/legal.md")
    finally:
        client.close()
    assert seen["raw"] == "/ftp/legal.md"
