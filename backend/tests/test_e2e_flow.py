from datetime import datetime, time, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import Membership, Role, User
from app.auth.passwords import hash_password
from app.branches.models import Branch
from app.bookings.models import BookingStatus
from app.clients.models import Client
from app.core.database import get_db
from app.employees.models import Employee, EmployeeService
from app.main import app
from app.resources.models import Resource, ResourceService
from app.schedules.models import EmployeeSchedule
from app.services.models import Service
from app.tenants.models import Base, Organization


@pytest.fixture
def e2e_client(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "e2e-secret-key-with-sufficient-entropy")
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)

    session = TestingSession()
    org = Organization(name="E2E Garage", timezone="UTC", is_active=True)
    session.add(org)
    session.flush()
    branch = Branch(organization_id=org.id, name="Main", timezone="UTC", is_active=True)
    owner = User(email="owner@e2e.test", password_hash=hash_password("e2e-owner-password"), is_active=True)
    session.add_all([branch, owner])
    session.flush()
    session.add(Membership(organization_id=org.id, branch_id=None, user_id=owner.id, role=Role.OWNER.value))
    service = Service(organization_id=org.id, name="Diagnostics", duration_min=60, buffer_before_min=0, buffer_after_min=0, is_active=True)
    client = Client(organization_id=org.id, name="E2E Client")
    employee = Employee(organization_id=org.id, branch_id=branch.id, first_name="Alex", last_name="Master", is_active=True)
    resource = Resource(organization_id=org.id, branch_id=branch.id, name="Diagnostic Bay", type="DIAGNOSTIC", is_active=True)
    session.add_all([service, client, employee, resource])
    session.flush()
    session.add_all([
        EmployeeSchedule(organization_id=org.id, employee_id=employee.id, weekday=0, work_start=time(8), work_end=time(20), is_active=True),
        EmployeeService(employee_id=employee.id, service_id=service.id),
        ResourceService(resource_id=resource.id, service_id=service.id),
    ])
    session.commit()
    ids = {"org": org.id, "branch": branch.id, "service": service.id, "client": client.id, "employee": employee.id, "resource": resource.id}
    session.close()

    def override_db():
        db = TestingSession()
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as http:
        yield http, ids
    app.dependency_overrides.clear()
    engine.dispose()


def test_full_admin_booking_flow(e2e_client):
    http, ids = e2e_client
    login = http.post("/api/v1/auth/login", json={"email": "owner@e2e.test", "password": "e2e-owner-password"})
    assert login.status_code == 200
    headers = {"Authorization": "Bearer " + login.json()["access_token"], "X-Organization-ID": str(ids["org"]), "X-Branch-ID": str(ids["branch"])}

    overview = http.get("/api/v1/overview", headers=headers)
    assert overview.status_code == 200

    create = http.post("/api/v1/bookings", headers=headers, json={
        "branch_id": ids["branch"], "service_id": ids["service"], "client_id": ids["client"],
        "employee_id": ids["employee"], "resource_id": ids["resource"],
        "starts_at": datetime(2026, 12, 21, 10, tzinfo=timezone.utc).isoformat(),
    })
    assert create.status_code == 201, create.text

    booking_id = create.json()["id"]
    reschedule = http.post(f"/api/v1/bookings/{booking_id}/reschedule", headers=headers, json={"starts_at": datetime(2026, 12, 21, 14, tzinfo=timezone.utc).isoformat()})
    assert reschedule.status_code == 200

    cancel = http.post(f"/api/v1/bookings/{booking_id}/cancel", headers=headers, json={"reason": "E2E cancellation"})
    assert cancel.status_code == 200
    assert cancel.json()["status"] == BookingStatus.CANCELLED.value
