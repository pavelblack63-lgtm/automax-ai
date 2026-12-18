from datetime import datetime, time, timezone

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.auth.models import Membership, Role, User
from app.bookings.history import BookingHistory
from app.bookings.models import BookingSource
from app.bookings.service import (
    BookingConflictError,
    CreateBooking,
    cancel_booking,
    create_booking,
    reschedule_booking,
)
from app.branches.models import Branch
from app.clients.models import Client
from app.employees.models import Employee, EmployeeService
from app.notifications.models import NotificationOutbox
from app.resources.models import Resource, ResourceService
from app.services.models import Service
from app.schedules.models import EmployeeSchedule
from app.tenants.models import Base, Organization


def setup_db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = Session(engine, expire_on_commit=False)
    org = Organization(name="Garage", timezone="UTC", is_active=True)
    session.add(org)
    session.flush()
    branch = Branch(organization_id=org.id, name="Main", timezone="UTC", is_active=True)
    user = User(email="owner@example.test", password_hash="hash", is_active=True)
    session.add_all([branch, user])
    session.flush()
    session.add(Membership(organization_id=org.id, branch_id=None, user_id=user.id, role=Role.OWNER.value))
    service = Service(organization_id=org.id, name="Service", duration_min=60, buffer_before_min=0, buffer_after_min=0, is_active=True)
    client = Client(organization_id=org.id, name="Client")
    employee = Employee(organization_id=org.id, branch_id=branch.id, first_name="Alex", last_name="Tech", is_active=True)
    resource = Resource(organization_id=org.id, branch_id=branch.id, name="Bay", type="DIAGNOSTIC", is_active=True)
    session.add_all([service, client, employee, resource])
    session.flush()
    session.add_all([
        EmployeeService(employee_id=employee.id, service_id=service.id),
        ResourceService(resource_id=resource.id, service_id=service.id),
        EmployeeSchedule(organization_id=org.id, employee_id=employee.id, weekday=0, work_start=time(8), work_end=time(20), is_active=True),
    ])
    session.commit()
    data = {"org": org, "branch": branch, "user": user, "service": service, "client": client, "employee": employee, "resource": resource}
    return engine, session, data


def tenant(data):
    return {"organization_id": data["org"].id, "user_id": data["user"].id, "branch_id": None}


def test_reschedule_conflict_preserves_old_booking():
    engine, session, data = setup_db()
    try:
        first = create_booking(session, CreateBooking(
            branch_id=data["branch"].id,
            service_id=data["service"].id,
            client_id=data["client"].id,
            employee_id=data["employee"].id,
            resource_id=data["resource"].id,
            starts_at=datetime(2026, 12, 21, 10, tzinfo=timezone.utc),
            source=BookingSource.ADMIN,
        ), authenticated_tenant=tenant(data))
        second = create_booking(session, CreateBooking(
            branch_id=data["branch"].id,
            service_id=data["service"].id,
            client_id=data["client"].id,
            employee_id=data["employee"].id,
            resource_id=data["resource"].id,
            starts_at=datetime(2026, 12, 21, 12, tzinfo=timezone.utc),
            source=BookingSource.ADMIN,
        ), authenticated_tenant=tenant(data))
        old_start = second.starts_at
        with pytest.raises(BookingConflictError):
            reschedule_booking(session, booking_id=second.id, starts_at=datetime(2026, 12, 21, 10, tzinfo=timezone.utc), authenticated_tenant=tenant(data))
        session.expire_all()
        unchanged = session.get(type(second), second.id)
        assert unchanged.starts_at == old_start
        assert session.scalar(select(BookingHistory.id).where(BookingHistory.booking_id == second.id).limit(1)) is None
    finally:
        session.close()
        engine.dispose()


def test_cancel_and_reschedule_create_history_and_outbox():
    engine, session, data = setup_db()
    try:
        booking = create_booking(session, CreateBooking(
            branch_id=data["branch"].id,
            service_id=data["service"].id,
            client_id=data["client"].id,
            employee_id=data["employee"].id,
            resource_id=data["resource"].id,
            starts_at=datetime(2026, 12, 21, 10, tzinfo=timezone.utc),
            source=BookingSource.ADMIN,
        ), authenticated_tenant=tenant(data))
        moved = reschedule_booking(session, booking_id=booking.id, starts_at=datetime(2026, 12, 21, 14, tzinfo=timezone.utc), authenticated_tenant=tenant(data))
        session.commit()
        assert moved.starts_at.hour == 14
        assert session.scalar(select(BookingHistory.id).where(BookingHistory.booking_id == moved.id).limit(1)) is not None
        cancelled = cancel_booking(session, booking_id=moved.id, reason="Client request", authenticated_tenant=tenant(data))
        assert cancelled.status.value == "CANCELLED"
        assert cancelled.cancellation_reason == "Client request"
        assert session.scalar(select(BookingHistory.id).where(BookingHistory.action == "CANCELLED").limit(1)) is not None
        assert session.scalar(select(NotificationOutbox.id).where(NotificationOutbox.event_type == "booking.cancelled").limit(1)) is not None
    finally:
        session.close()
        engine.dispose()
