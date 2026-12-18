from datetime import datetime, time, timezone

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.audit.models import AuditLog
from app.auth.models import Membership, Role, User
from app.bookings.models import Booking, BookingSource, BookingStatus
from app.bookings.service import (
    BookingConflictError,
    BookingPermissionError,
    CreateBooking,
    create_booking,
)
from app.clients.models import Client
from app.schedules.models import EmployeeSchedule
from app.employees.models import Employee, EmployeeService
from app.notifications.models import NotificationOutbox
from app.resources.models import Resource, ResourceService
from app.services.models import Service
from app.tenants.context import reset_tenant, set_tenant
from app.tenants.models import Base, Branch, Organization

# Import all table modules before create_all.
from app.schedules import models as _schedule_models  # noqa: F401


@pytest.fixture

def db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = Session(engine, expire_on_commit=False)

    org = Organization(name="Garage One", timezone="Europe/Moscow")
    session.add(org)
    session.flush()
    branch = Branch(organization_id=org.id, name="Central", timezone="Europe/Moscow", is_active=True)
    user = User(email="owner@example.test", password_hash="hashed", is_active=True)
    session.add_all([branch, user])
    session.flush()
    session.add(Membership(organization_id=org.id, branch_id=branch.id, user_id=user.id, role=Role.OWNER.value))
    service = Service(organization_id=org.id, name="Oil change", duration_min=60, buffer_before_min=10, buffer_after_min=15, is_active=True)
    client1 = Client(organization_id=org.id, name="Client One")
    client2 = Client(organization_id=org.id, name="Client Two")
    employee1 = Employee(organization_id=org.id, branch_id=branch.id, first_name="Maks", last_name="One", is_active=True)
    employee2 = Employee(organization_id=org.id, branch_id=branch.id, first_name="Maks", last_name="Two", is_active=True)
    resource = Resource(organization_id=org.id, branch_id=branch.id, name="Lift 1", type="LIFT", is_active=True)
    session.add_all([service, client1, client2, employee1, employee2, resource])
    session.flush()
    session.add_all([
        EmployeeSchedule(organization_id=org.id, employee_id=employee1.id, weekday=0, work_start=time(8), work_end=time(20), is_active=True),
        EmployeeSchedule(organization_id=org.id, employee_id=employee2.id, weekday=0, work_start=time(8), work_end=time(20), is_active=True),
        EmployeeService(employee_id=employee1.id, service_id=service.id),
        EmployeeService(employee_id=employee2.id, service_id=service.id),
        ResourceService(resource_id=resource.id, service_id=service.id),
    ])
    session.commit()
    data = {
        "org": org,
        "branch": branch,
        "user": user,
        "service": service,
        "client1": client1,
        "client2": client2,
        "employee1": employee1,
        "employee2": employee2,
        "resource": resource,
    }
    try:
        yield session, data
    finally:
        session.close()
        engine.dispose()


def command(data, *, client="client1", employee="employee1", resource="resource", hour=10):
    return CreateBooking(
        branch_id=data["branch"].id,
        service_id=data["service"].id,
        client_id=data[client].id,
        employee_id=data[employee].id if employee else None,
        resource_id=data[resource].id if resource else None,
        starts_at=datetime(2026, 12, 21, hour, tzinfo=timezone.utc),
        source=BookingSource.ADMIN,
    )


def test_create_booking_persists_booking_audit_and_outbox(db):
    session, data = db
    token = set_tenant(organization_id=data["org"].id, user_id=data["user"].id)
    try:
        booking = create_booking(session, command(data))
        assert booking.status == BookingStatus.CONFIRMED
        assert booking.starts_at.hour == 10
        assert booking.ends_at.hour == 11
        assert booking.reserved_starts_at.minute == 50
        assert booking.reserved_ends_at.hour == 11 and booking.reserved_ends_at.minute == 15
        assert session.scalar(select(func.count()).select_from(NotificationOutbox)) == 1
        assert session.scalar(select(func.count()).select_from(AuditLog)) == 1
    finally:
        reset_tenant(token)


def test_conflicting_employee_is_rejected_transactionally(db):
    session, data = db
    token = set_tenant(organization_id=data["org"].id, user_id=data["user"].id)
    try:
        create_booking(session, command(data))
        with pytest.raises(BookingConflictError):
            create_booking(session, command(data, client="client2", hour=10))
        assert session.scalar(select(func.count()).select_from(Booking)) == 1
        assert session.scalar(select(func.count()).select_from(NotificationOutbox)) == 1
    finally:
        reset_tenant(token)


def test_conflicting_resource_is_rejected_with_different_employee(db):
    session, data = db
    token = set_tenant(organization_id=data["org"].id, user_id=data["user"].id)
    try:
        create_booking(session, command(data))
        with pytest.raises(BookingConflictError):
            create_booking(session, command(data, client="client2", employee="employee2", hour=10))
    finally:
        reset_tenant(token)


def test_unrelated_tenant_cannot_book_branch(db):
    session, data = db
    token = set_tenant(organization_id=data["org"].id + 100, user_id=data["user"].id)
    try:
        with pytest.raises(BookingPermissionError):
            create_booking(session, command(data))
        assert session.scalar(select(func.count()).select_from(Booking)) == 0
    finally:
        reset_tenant(token)
