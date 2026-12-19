import pytest

from app import create_app
from app.config import Config


@pytest.fixture
def client():
    cfg = Config(supabase_url="https://example.supabase.co", supabase_anon_key="anon")
    return create_app(cfg).test_client()


def test_health_is_public(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.get_json() == {"status": "ok"}


def test_unknown_route_returns_json_404(client):
    resp = client.get("/api/nope")
    assert resp.status_code == 404
    assert resp.get_json()["error"] == "not_found"
