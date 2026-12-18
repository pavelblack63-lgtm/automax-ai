from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_calendar_requires_authentication():
    response = client.get("/api/v1/calendar?branch_id=1&date_from=2026-12-21T00:00:00Z&date_to=2026-12-22T00:00:00Z")
    assert response.status_code == 401
