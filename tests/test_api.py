from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kit.server import create_app

DEMO_DIR = Path(__file__).resolve().parent.parent / 'demo'


@pytest.fixture
def client():
    return TestClient(create_app())


def test_demo_returns_discrepancy(client):
    resp = client.post('/api/demo')
    assert resp.status_code == 200
    data = resp.json()
    assert 'id' in data
    results = data['results']
    assert len(results) == 1
    assert results[0]['status'] == 'discrepancy'
    assert len(results[0]['discrepancies']) == 1
    assert results[0]['discrepancies'][0]['kind'] == 'amount_mismatch'


def test_get_run_by_id(client):
    resp = client.post('/api/demo')
    run_id = resp.json()['id']
    resp2 = client.get(f'/api/runs/{run_id}')
    assert resp2.status_code == 200
    assert resp2.json()['id'] == run_id


def test_get_run_csv(client):
    resp = client.post('/api/demo')
    run_id = resp.json()['id']
    resp2 = client.get(f'/api/runs/{run_id}/csv')
    assert resp2.status_code == 200
    assert resp2.headers['content-type'].startswith('text/csv')
    body = resp2.text
    assert body.split('\n')[0].startswith('order_no,status')
    assert 'attachment' in resp2.headers.get('content-disposition', '')


def test_run_not_found(client):
    assert client.get('/api/runs/doesnotexist').status_code == 404
    assert client.get('/api/runs/doesnotexist/csv').status_code == 404


def test_reconcile_with_demo_files(client):
    demo_files = sorted(
        p for p in DEMO_DIR.iterdir()
        if p.suffix.lower() in ('.xlsx', '.csv', '.pdf')
    )
    files = [
        ('files', (p.name, p.read_bytes(), 'application/octet-stream'))
        for p in demo_files
    ]
    resp = client.post('/api/reconcile', files=files)
    assert resp.status_code == 200
    data = resp.json()
    assert len(data['results']) == 1
    assert data['results'][0]['status'] == 'discrepancy'
    assert data['results'][0]['discrepancies'][0]['kind'] == 'amount_mismatch'


def test_reconcile_path_traversal(client):
    files = [('files', ('../evil.txt', b'x', 'application/octet-stream'))]
    resp = client.post('/api/reconcile', files=files)
    assert resp.status_code == 200
    data = resp.json()
    doc_names = [d['name'] for d in data['documents']]
    assert 'evil.txt' in doc_names


def test_reconcile_without_files(client):
    resp = client.post('/api/reconcile')
    assert resp.status_code == 422
