from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_security_headers_are_present():
    response = client.get("/api/v1/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
