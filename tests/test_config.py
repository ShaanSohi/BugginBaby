from ipaddress import IPv4Network

import pytest

from bugginbaby.config import load_settings


def test_settings_defaults():
    s = load_settings({})
    assert s.lab_subnet == IPv4Network("172.30.0.0/24")
    assert s.lab_network == "labnet"


def test_settings_from_env():
    s = load_settings({"LAB_SUBNET": "10.99.0.0/24", "LAB_NETWORK": "mylab"})
    assert s.lab_subnet == IPv4Network("10.99.0.0/24")
    assert s.lab_network == "mylab"


@pytest.mark.parametrize("subnet", ["8.8.8.0/24", "10.0.0.0/8", "0.0.0.0/0", "fd00::/64", "garbage", "172.30.0.5/24"])
def test_settings_reject_public_or_wide_subnet(subnet):
    with pytest.raises(ValueError):
        load_settings({"LAB_SUBNET": subnet})


def test_settings_reject_empty_network_name():
    with pytest.raises(ValueError):
        load_settings({"LAB_NETWORK": "  "})
