import pytest
from fastapi.testclient import TestClient
from kit.server import create_app, HOST, PORT


def test_health():
    client = TestClient(create_app())
    resp = client.get('/api/health')
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "version": "0.1.0"}


def test_host_port():
    assert HOST == '127.0.0.1'
    assert PORT == 8710
