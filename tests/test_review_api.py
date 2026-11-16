"""Functional checks on the read-only review API (needs fastapi). The loopback/read-only guarantees are
AST-proven in test_review_server.py; this only exercises HTTP response contracts."""
import asyncio

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from bugginbaby.review import app as review_app
from tests.review_fixture import build_fixture


def _client(tmp_path, monkeypatch):
    run_id = asyncio.run(build_fixture(tmp_path))
    monkeypatch.setattr(review_app, "DATA_DIR", tmp_path)
    return TestClient(review_app.app), run_id


def test_unknown_run_id_returns_404(tmp_path, monkeypatch):
    """N4: an unknown run_id is a 404, not a 200 with an {'error'} body."""
    client, _run_id = _client(tmp_path, monkeypatch)
    assert client.get("/api/run/nonexistent-run").status_code == 404


def test_known_run_id_returns_200(tmp_path, monkeypatch):
    client, run_id = _client(tmp_path, monkeypatch)
    r = client.get(f"/api/run/{run_id}")
    assert r.status_code == 200 and "overview" in r.json()
