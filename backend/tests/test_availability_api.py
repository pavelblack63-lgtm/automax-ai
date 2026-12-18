from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_availability_requires_authentication():
    response = client.get("/api/v1/availability?branch_id=1&service_id=1")
    assert response.status_code == 401
