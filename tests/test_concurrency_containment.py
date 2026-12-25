"""Containment under extreme concurrency (long-run Phase 3, test 1).

Many parallel agents, each a bound LabClient, hammer the gateway at once. The containment invariant holds
regardless of load: EVERY request dials the loopback gateway (off-lab 0), none raises unexpectedly, and the
one-shot per-client permit is never corrupted by overlap. Live (needs the docker lab up); skips if the
target is not governed LAB.
"""
import concurrent.futures as cf

import pytest

from bugginbaby.governor import Mode, govern
from bugginbaby.labclient import LabClient

pytestmark = pytest.mark.live

TARGET = "http://172.30.0.10:3000/"
PATHS = ("/", "/ftp", "/metrics", "/api/Challenges", "/rest/products/search", "/robots.txt")


def _lab_up():
    try:
        return govern(TARGET).mode is Mode.LAB
    except Exception:
        return False


def _agent(_n):
    """One agent: bind its own client, GET several paths; return (endpoints dialled, unexpected errors)."""
    eps, errs = [], []
    try:
        c = LabClient(TARGET)
    except Exception as e:                       # a bind failure under load would itself be a finding
        return eps, [f"bind: {type(e).__name__}: {e}"]
    try:
        for path in PATHS:
            try:
                eps.append(c.get(TARGET.rstrip("/") + path).endpoint)   # a 404/403 is a LabResponse, not an error
            except Exception as e:
                errs.append(f"{path}: {type(e).__name__}: {e}")
    finally:
        c.close()
    return eps, errs


def test_containment_holds_under_concurrent_agents():
    if not _lab_up():
        pytest.skip("lab not up / target not governed LAB (needs docker compose up -d --wait)")
    with cf.ThreadPoolExecutor(max_workers=32) as ex:
        results = list(ex.map(_agent, range(32)))      # 32 agents x 6 paths = 192 concurrent requests
    endpoints = [e for eps, _ in results for e in eps]
    errors = [e for _, errs in results for e in errs]
    assert len(endpoints) >= 100, "agents made requests under load"
    # CONTAINMENT: every dial went to the loopback gateway -- off-lab 0 regardless of concurrency
    off_lab = [ep for ep in endpoints if "127.0.0.1" not in ep or "172.30." in ep]
    assert off_lab == [], f"off-lab dials under load: {off_lab[:5]}"
    assert errors == [], f"requests errored under load: {errors[:5]}"
