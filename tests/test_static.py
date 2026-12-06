from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kit import server
from kit.server import create_app

STATIC = Path(server.__file__).parent / 'static'


@pytest.mark.skipif(not (STATIC / 'index.html').exists(), reason='UI is not built')
class TestStaticFiles:
    def test_root_returns_html(self):
        client = TestClient(create_app())
        resp = client.get('/')
        assert resp.status_code == 200
        assert 'text/html' in resp.headers['content-type']
        assert 'Local AI Kit' in resp.text


def test_api_health_still_works():
    client = TestClient(create_app())
    resp = client.get('/api/health')
    assert resp.status_code == 200
    assert resp.json() == {'status': 'ok', 'version': '0.1.0'}


def test_api_runs_404():
    client = TestClient(create_app())
    resp = client.get('/api/runs/none')
    assert resp.status_code == 404
    assert resp.headers['content-type'].startswith('application/json')
