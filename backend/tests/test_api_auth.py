"""Access control on the HTTP API."""

import pytest
from fastapi.testclient import TestClient

from app.main import app, state

ADMIN = {"authorization": "Bearer test-admin-token"}

ADMIN_ENDPOINTS = [
    ("get", "/api/health/llm", None),
    ("get", "/api/notices", None),
    ("get", "/api/notices/x", None),
    ("delete", "/api/notices/x", None),
    ("get", "/api/sync", None),
    ("post", "/api/sync", None),
    ("post", "/api/sync/mwa", None),
    ("put", "/api/sync/auto", {"enabled": False}),
    ("post", "/api/notices", {"text": "ประกาศ"}),
    ("post", "/api/notices/fetch", {"url": "https://example.com"}),
]


@pytest.fixture
def client():
    return TestClient(app)


@pytest.mark.parametrize("method,path,body", ADMIN_ENDPOINTS)
def test_admin_endpoints_reject_missing_and_wrong_token(client, method, path, body):
    assert client.request(method, path, json=body).status_code == 401
    assert client.request(method, path, json=body, headers={"authorization": "Bearer wrong"}).status_code == 401


def test_upload_requires_admin(client):
    r = client.post("/api/notices/upload", files={"file": ("a.txt", "ประกาศ".encode())})
    assert r.status_code == 401


@pytest.mark.parametrize("method,path,body", ADMIN_ENDPOINTS)
def test_empty_admin_token_closes_admin_endpoints(client, monkeypatch, method, path, body):
    monkeypatch.setattr(state.settings, "admin_token", "")
    assert client.request(method, path, json=body, headers={"authorization": "Bearer "}).status_code == 401
    assert client.request(method, path, json=body, headers=ADMIN).status_code == 401


def test_admin_token_opens_admin_list(client):
    assert client.get("/api/notices", headers=ADMIN).status_code == 200


def test_public_endpoints_stay_open(client):
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/reference").status_code == 200
