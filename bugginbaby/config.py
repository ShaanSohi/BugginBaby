"""Runtime settings, read from .env / the environment (shared with docker compose)."""
import os
from collections.abc import Mapping
from dataclasses import dataclass
from ipaddress import IPv4Network

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    lab_subnet: IPv4Network
    lab_network: str
    auto_sign: bool = True   # #15: auto-sign finished run transcripts (BUGGINBABY_AUTO_SIGN=off to disable)


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    if env is None:
        load_dotenv()
        env = os.environ
    subnet = IPv4Network(env.get("LAB_SUBNET", "172.30.0.0/24"))  # ValueError on garbage, IPv6, host bits
    # A wide or public "lab" subnet would make the allowlist meaningless.
    if not subnet.is_private or subnet.prefixlen < 16:
        raise ValueError(f"LAB_SUBNET {subnet} must be a private IPv4 range, /16 or narrower")
    network = env.get("LAB_NETWORK", "labnet").strip()
    if not network:
        raise ValueError("LAB_NETWORK must not be empty")
    auto_sign = env.get("BUGGINBABY_AUTO_SIGN", "on").strip().lower() not in ("0", "false", "no", "off")
    return Settings(lab_subnet=subnet, lab_network=network, auto_sign=auto_sign)
