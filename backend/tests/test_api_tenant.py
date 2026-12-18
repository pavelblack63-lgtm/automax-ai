from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_without_tenant():
    response = client.get("/api/v1/health")
    assert response.status_code == 200


def test_organizations_requires_tenant_context():
    response = client.get("/api/v1/organizations")
    assert response.status_code == 401
    assert response.json()["detail"] == "Authentication required"


def test_branches_requires_tenant_context():
    response = client.get("/api/v1/branches")
    assert response.status_code == 401
