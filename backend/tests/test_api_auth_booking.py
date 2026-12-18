from datetime import datetime, time, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import Membership, Role, User
from app.auth.passwords import hash_password
from app.bookings.models import BookingSource
from app.branches.models import Branch
from app.clients.models import Client
from app.core.database import get_db
from app.employees.models import Employee, EmployeeService
from app.main import app
from app.resources.models import Resource, ResourceService
from app.services.models import Service
from app.schedules.models import EmployeeSchedule
from app.tenants.models import Base, Organization
from app.schedules import models as _schedule_models  # noqa: F401


@pytest.fixture
def api_client(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-with-enough-entropy-only-for-tests")
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)

    session = TestingSession()
    org = Organization(name="API Garage", timezone="Europe/Moscow", is_active=True)
    session.add(org)
    session.flush()
    branch = Branch(organization_id=org.id, name="Main", timezone="Europe/Moscow", is_active=True)
    user = User(email="api@example.test", password_hash=hash_password("correct-horse-battery"), is_active=True)
    session.add_all([branch, user])
    session.flush()
    session.add(Membership(organization_id=org.id, branch_id=branch.id, user_id=user.id, role=Role.OWNER.value))
    viewer = User(email="viewer@example.test", password_hash=hash_password("viewer-test-password"), is_active=True)
    session.add(viewer)
    session.flush()
    session.add(Membership(organization_id=org.id, branch_id=branch.id, user_id=viewer.id, role=Role.VIEWER.value))
    service = Service(organization_id=org.id, name="Inspection", duration_min=45, buffer_before_min=5, buffer_after_min=10, is_active=True)
    client = Client(organization_id=org.id, name="Customer")
    employee = Employee(organization_id=org.id, branch_id=branch.id, first_name="Alex", last_name="Tech", is_active=True)
    resource = Resource(organization_id=org.id, branch_id=branch.id, name="Diagnostic bay", type="DIAGNOSTIC", is_active=True)
    session.add_all([service, client, employee, resource])
    session.flush()
    session.add_all([
        EmployeeSchedule(organization_id=org.id, employee_id=employee.id, weekday=0, work_start=time(8), work_end=time(20), is_active=True),
        EmployeeService(employee_id=employee.id, service_id=service.id),
        ResourceService(resource_id=resource.id, service_id=service.id),
    ])
    session.commit()
    ids = {"organization": org.id, "branch": branch.id, "user": user.id, "viewer_user": viewer.id, "service": service.id, "client": client.id, "employee": employee.id, "resource": resource.id}
    session.close()

    def override_get_db():
        db = TestingSession()
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client_app:
        yield client_app, ids
    app.dependency_overrides.clear()
    engine.dispose()


def auth_headers(client_app, ids):
    response = client_app.post("/api/v1/auth/login", json={"email": "API@example.test", "password": "correct-horse-battery"})
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {
        "Authorization": f"Bearer {token}",
        "X-Organization-ID": str(ids["organization"]),
        "X-Branch-ID": str(ids["branch"]),
    }


def test_login_and_membership_scoped_reads(api_client):
    client_app, ids = api_client
    headers = auth_headers(client_app, ids)
    me = client_app.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "api@example.test"

    organizations = client_app.get("/api/v1/organizations", headers={"Authorization": headers["Authorization"]})
    branches = client_app.get("/api/v1/branches", headers=headers)
    assert [row["id"] for row in organizations.json()] == [ids["organization"]]
    assert [row["id"] for row in branches.json()] == [ids["branch"]]
    overview = client_app.get("/api/v1/overview", headers=headers)
    assert overview.status_code == 200
    assert overview.json()["bookings_today"] == 0
    assert overview.json()["integrations"] == []


def test_booking_api_creates_real_booking_and_outbox(api_client):
    client_app, ids = api_client
    headers = auth_headers(client_app, ids)
    response = client_app.post("/api/v1/bookings", headers=headers, json={
        "branch_id": ids["branch"],
        "service_id": ids["service"],
        "client_id": ids["client"],
        "employee_id": ids["employee"],
        "resource_id": ids["resource"],
        "starts_at": datetime(2026, 12, 21, 10, tzinfo=timezone.utc).isoformat(),
    })
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["status"] == "CONFIRMED"
    assert created["source"] == BookingSource.ADMIN.value

    listing = client_app.get("/api/v1/bookings", headers=headers)
    assert listing.status_code == 200
    assert len(listing.json()) == 1
    assert listing.json()[0]["id"] == created["id"]


def test_viewer_cannot_create_service(api_client):
    client_app, ids = api_client
    login = client_app.post("/api/v1/auth/login", json={"email": "viewer@example.test", "password": "viewer-test-password"})
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {
        "Authorization": f"Bearer {token}",
        "X-Organization-ID": str(ids["organization"]),
        "X-Branch-ID": str(ids["branch"]),
    }
    response = client_app.post("/api/v1/services", headers=headers, json={
        "name": "Forbidden service",
        "duration_min": 30,
    })
    assert response.status_code in (403, 401)


def test_service_crud_rejects_unknown_tenant(api_client):
    client_app, ids = api_client
    headers = auth_headers(client_app, ids)
    response = client_app.get("/api/v1/services", headers={
        **headers,
        "X-Organization-ID": str(ids["organization"] + 100),
    })
    assert response.status_code == 403


def test_token_cannot_select_another_organization(api_client):
    client_app, ids = api_client
    response = client_app.get("/api/v1/branches", headers={
        **auth_headers(client_app, ids),
        "X-Organization-ID": str(ids["organization"] + 100),
    })
    assert response.status_code == 403
