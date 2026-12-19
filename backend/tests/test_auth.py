import pytest
import requests

from app import create_app
from app.config import Config


class FakeResponse:
    def __init__(self, status, body=None):
        self.status_code = status
        self._body = body or {}

    def json(self):
        return self._body


@pytest.fixture
def client():
    cfg = Config(supabase_url="https://example.supabase.co", supabase_anon_key="anon")
    return create_app(cfg).test_client()


def test_no_token_is_rejected(client):
    resp = client.get("/api/me")
    assert resp.status_code == 401
    assert resp.get_json()["error"] == "login_required"


def test_bad_token_is_rejected(client, monkeypatch):
    monkeypatch.setattr("app.auth.requests.get", lambda *a, **k: FakeResponse(401))
    resp = client.get("/api/me", headers={"Authorization": "Bearer bad"})
    assert resp.status_code == 401
    assert resp.get_json()["error"] == "invalid_session"


def test_valid_token_returns_user(client, monkeypatch):
    monkeypatch.setattr(
        "app.auth.requests.get",
        lambda *a, **k: FakeResponse(200, {"id": "u1", "email": "a@b.com"}),
    )
    resp = client.get("/api/me", headers={"Authorization": "Bearer good"})
    assert resp.status_code == 200
    assert resp.get_json() == {"id": "u1", "email": "a@b.com"}


def test_auth_service_down_returns_503(client, monkeypatch):
    def boom(*a, **k):
        raise requests.ConnectionError()

    monkeypatch.setattr("app.auth.requests.get", boom)
    resp = client.get("/api/me", headers={"Authorization": "Bearer x"})
    assert resp.status_code == 503


def test_missing_config_returns_503():
    client = create_app(Config()).test_client()
    resp = client.get("/api/me", headers={"Authorization": "Bearer x"})
    assert resp.status_code == 503
    assert resp.get_json()["error"] == "auth_not_configured"
