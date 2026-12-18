from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_admin_crud_requires_authentication():
    assert client.get("/api/v1/users").status_code == 401
    assert client.post("/api/v1/branches", json={"name": "Main"}).status_code == 401
    assert client.post("/api/v1/integrations", json={"provider": "TELEGRAM", "token": "secret"}).status_code == 401


def test_integration_status_requires_authentication():
    assert client.get("/api/v1/integrations/status").status_code == 401
