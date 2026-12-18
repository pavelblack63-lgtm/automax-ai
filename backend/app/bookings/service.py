"""Transactional booking service backed by SQLAlchemy.

Tenant identity is taken exclusively from the authenticated server context.
All resource locks, conflict checks, booking creation and outbox insertion are
performed in one database transaction.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
from contextlib import nullcontext

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.audit.models import AuditLog
from app.auth.models import Membership
from app.bookings.models import Booking, BookingSource, BookingStatus
from app.bookings.history import BookingHistory
from app.branches.models import Branch
from app.clients.models import Client
from app.employees.models import Employee, EmployeeService
from app.notifications.models import NotificationOutbox
from app.resources.models import Resource, ResourceService
from app.services.models import Service
from app.schedules.availability import employee_covers_interval, resource_covers_interval
from app.tenants.context import get_tenant


class BookingConflictError(Exception):
    """The selected employee or service resource is no longer available."""


class BookingNotFoundError(Exception):
    pass


class BookingPermissionError(Exception):
    pass


class BookingValidationError(Exception):
    pass


@dataclass(frozen=True)
class CreateBooking:
    branch_id: int
    service_id: int
    client_id: int
    starts_at: datetime
    source: BookingSource
    employee_id: int | None = None
    resource_id: int | None = None
    confirmed: bool = True


def intervals_overlap(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> bool:
    """Whether two half-open time ranges [start, end) overlap."""
    return a_start < b_end and b_start < a_end


def _lock_id(value: str) -> int:
    raw = hashlib.sha256(value.encode("utf-8")).digest()[:8]
    return int.from_bytes(raw, byteorder="big", signed=True)


def _lock_resources(session: Session, organization_id: int, resource_keys: list[str]) -> None:
    """Serialize concurrent bookings for each resource on PostgreSQL.

    SQLite uses BEGIN IMMEDIATE before reads/writes; this obtains its single
    writer reservation and serializes the availability check and insert.
    """
    connection = session.connection()
    dialect = connection.dialect.name
    if dialect == "sqlite":
        connection.exec_driver_sql("BEGIN IMMEDIATE")
    elif dialect == "postgresql":
        for key in sorted(set(resource_keys)):
            lock = _lock_id(f"{organization_id}:{key}")
            session.execute(text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": lock})


def _has_membership(session: Session, organization_id: int, user_id: int | None, branch_id: int) -> bool:
    if user_id is None:
        return False
    return session.scalar(
        select(Membership.id).where(
            Membership.organization_id == organization_id,
            Membership.user_id == user_id,
            (Membership.branch_id.is_(None)) | (Membership.branch_id == branch_id),
        ).limit(1)
    ) is not None


def create_booking(
    session: Session,
    command: CreateBooking,
    *,
    authenticated_tenant: dict | None = None,
) -> Booking:
    """Create a booking atomically and enqueue its notification in the same tx.

    HTTP callers must pass tenant data produced by the JWT/membership dependency.
    The ContextVar fallback is reserved for trusted in-process adapters/tests.
    """
    tenant = authenticated_tenant if authenticated_tenant is not None else get_tenant()
    organization_id = int(tenant["organization_id"])
    actor_user_id = tenant.get("user_id")

    if command.starts_at.tzinfo is None or command.starts_at.utcoffset() is None:
        raise BookingValidationError("starts_at must include a timezone")
    starts_at = command.starts_at.astimezone(timezone.utc)

    try:
        with _begin_if_needed(session):
            branch = session.scalar(select(Branch).where(
                Branch.id == command.branch_id,
                Branch.organization_id == organization_id,
                Branch.is_active.is_(True),
            ))
            service = session.scalar(select(Service).where(
                Service.id == command.service_id,
                Service.organization_id == organization_id,
                Service.is_active.is_(True),
            ))
            client = session.scalar(select(Client).where(
                Client.id == command.client_id,
                Client.organization_id == organization_id,
            ))
            if branch is None or service is None or client is None:
                raise BookingPermissionError("Branch, service or client does not belong to this organization")
            if not _has_membership(session, organization_id, actor_user_id, branch.id):
                raise BookingPermissionError("Authenticated user has no access to this branch")
            if service.duration_min <= 0 or service.buffer_before_min < 0 or service.buffer_after_min < 0:
                raise BookingValidationError("Service duration and buffers are invalid")

            employee = None
            if command.employee_id is not None:
                employee = session.scalar(select(Employee).where(
                    Employee.id == command.employee_id,
                    Employee.organization_id == organization_id,
                    Employee.branch_id == branch.id,
                    Employee.is_active.is_(True),
                ))
                if employee is None or session.scalar(select(EmployeeService.employee_id).where(
                    EmployeeService.employee_id == employee.id,
                    EmployeeService.service_id == service.id,
                ).limit(1)) is None:
                    raise BookingValidationError("Employee is not active or cannot perform this service")

            resource = None
            if command.resource_id is not None:
                resource = session.scalar(select(Resource).where(
                    Resource.id == command.resource_id,
                    Resource.organization_id == organization_id,
                    Resource.branch_id == branch.id,
                    Resource.is_active.is_(True),
                ))
                if resource is None or session.scalar(select(ResourceService.resource_id).where(
                    ResourceService.resource_id == resource.id,
                    ResourceService.service_id == service.id,
                ).limit(1)) is None:
                    raise BookingValidationError("Resource is not active or is incompatible with this service")

            if employee is None and resource is None:
                raise BookingValidationError("At least one reservable employee or resource is required")

            ends_at = starts_at + timedelta(minutes=service.duration_min)
            reserved_starts_at = starts_at - timedelta(minutes=service.buffer_before_min)
            reserved_ends_at = ends_at + timedelta(minutes=service.buffer_after_min)

            if employee is not None and not employee_covers_interval(
                session,
                organization_id=organization_id,
                employee_id=employee.id,
                branch_timezone=branch.timezone,
                reserved_starts_at=reserved_starts_at,
                reserved_ends_at=reserved_ends_at,
            ):
                raise BookingValidationError("Employee is outside the working schedule")
            if resource is not None and not resource_covers_interval(
                session,
                organization_id=organization_id,
                resource_id=resource.id,
                branch_timezone=branch.timezone,
                reserved_starts_at=reserved_starts_at,
                reserved_ends_at=reserved_ends_at,
            ):
                raise BookingValidationError("Resource is unavailable due to an exception")

            resource_keys = []
            if employee is not None:
                resource_keys.append(f"employee:{employee.id}")
            if resource is not None:
                resource_keys.append(f"resource:{resource.id}")
            _lock_resources(session, organization_id, resource_keys)

            ends_at = starts_at + timedelta(minutes=service.duration_min)
            reserved_starts_at = starts_at - timedelta(minutes=service.buffer_before_min)
            reserved_ends_at = ends_at + timedelta(minutes=service.buffer_after_min)
            blocking = [BookingStatus.PENDING.value, BookingStatus.CONFIRMED.value]

            for key, value in (("employee_id", employee.id if employee else None), ("resource_id", resource.id if resource else None)):
                if value is None:
                    continue
                conflict = session.scalar(select(Booking.id).where(
                    Booking.organization_id == organization_id,
                    getattr(Booking, key) == value,
                    Booking.status.in_(blocking),
                    Booking.reserved_starts_at < reserved_ends_at,
                    Booking.reserved_ends_at > reserved_starts_at,
                ).limit(1))
                if conflict is not None:
                    raise BookingConflictError("Selected time is no longer available")

            booking = Booking(
                organization_id=organization_id,
                branch_id=branch.id,
                client_id=client.id,
                service_id=service.id,
                employee_id=employee.id if employee else None,
                resource_id=resource.id if resource else None,
                starts_at=starts_at,
                ends_at=ends_at,
                reserved_starts_at=reserved_starts_at,
                reserved_ends_at=reserved_ends_at,
                status=BookingStatus.CONFIRMED if command.confirmed else BookingStatus.PENDING,
                source=command.source,
            )
            session.add(booking)
            session.flush()

            event_payload = json.dumps({
                "booking_id": booking.id,
                "branch_id": branch.id,
                "service_id": service.id,
                "starts_at": starts_at.isoformat(),
                "status": booking.status.value,
            }, separators=(",", ":"))
            session.add(NotificationOutbox(
                organization_id=organization_id,
                event_type="booking.created",
                channel=command.source.value,
                payload=event_payload,
                status="PENDING",
                attempts=0,
            ))
            session.add(AuditLog(
                organization_id=organization_id,
                actor_user_id=actor_user_id,
                action="booking.created",
                entity_type="booking",
                entity_id=str(booking.id),
                details=json.dumps({"source": command.source.value}, separators=(",", ":")),
            ))
            session.flush()
            session.refresh(booking)
            return booking
    except IntegrityError as exc:
        raise BookingConflictError("Booking conflicts with an existing reservation") from exc


def reschedule_booking(
    session: Session,
    *,
    booking_id: int,
    starts_at: datetime,
    authenticated_tenant: dict,
) -> Booking:
    """Reschedule atomically. The old interval remains if the new interval conflicts."""
    if starts_at.tzinfo is None or starts_at.utcoffset() is None:
        raise BookingValidationError("starts_at must include a timezone")
    organization_id = int(authenticated_tenant["organization_id"])
    actor_user_id = authenticated_tenant.get("user_id")

    try:
        with _begin_if_needed(session):
            booking = session.scalar(select(Booking).where(
                Booking.id == booking_id,
                Booking.organization_id == organization_id,
                Booking.status.in_([BookingStatus.PENDING, BookingStatus.CONFIRMED]),
            ))
            if booking is None:
                raise BookingNotFoundError("Booking not found")

            branch = session.scalar(select(Branch).where(
                Branch.id == booking.branch_id,
                Branch.organization_id == organization_id,
            ))
            service = session.scalar(select(Service).where(
                Service.id == booking.service_id,
                Service.organization_id == organization_id,
            ))
            if branch is None or service is None:
                raise BookingPermissionError("Booking entities do not belong to this organization")
            if tenant_branch := authenticated_tenant.get("branch_id"):
                if tenant_branch != branch.id:
                    raise BookingPermissionError("Booking branch is outside the authenticated scope")
            if not _has_membership(session, organization_id, actor_user_id, branch.id):
                raise BookingPermissionError("Authenticated user has no access to this branch")

            starts_at_utc = starts_at.astimezone(timezone.utc)
            ends_at = starts_at_utc + timedelta(minutes=service.duration_min)
            reserved_start = starts_at_utc - timedelta(minutes=service.buffer_before_min)
            reserved_end = ends_at + timedelta(minutes=service.buffer_after_min)

            resource_keys: list[str] = []
            if booking.employee_id is not None:
                employee = session.get(Employee, booking.employee_id)
                if employee is None:
                    raise BookingValidationError("Employee no longer exists")
                if not employee_covers_interval(
                    session,
                    organization_id=organization_id,
                    employee_id=employee.id,
                    branch_timezone=branch.timezone,
                    reserved_starts_at=reserved_start,
                    reserved_ends_at=reserved_end,
                ):
                    raise BookingValidationError("Employee is outside the working schedule")
                resource_keys.append(f"employee:{employee.id}")
            if booking.resource_id is not None:
                resource = session.get(Resource, booking.resource_id)
                if resource is None:
                    raise BookingValidationError("Resource no longer exists")
                if not resource_covers_interval(
                    session,
                    organization_id=organization_id,
                    resource_id=resource.id,
                    branch_timezone=branch.timezone,
                    reserved_starts_at=reserved_start,
                    reserved_ends_at=reserved_end,
                ):
                    raise BookingValidationError("Resource is unavailable due to an exception")
                resource_keys.append(f"resource:{resource.id}")

            _lock_resources(session, organization_id, resource_keys)
            for key, value in (("employee_id", booking.employee_id), ("resource_id", booking.resource_id)):
                if value is None:
                    continue
                conflict = session.scalar(select(Booking.id).where(
                    Booking.organization_id == organization_id,
                    getattr(Booking, key) == value,
                    Booking.id != booking.id,
                    Booking.status.in_([BookingStatus.PENDING.value, BookingStatus.CONFIRMED.value]),
                    Booking.reserved_starts_at < reserved_end,
                    Booking.reserved_ends_at > reserved_start,
                ).limit(1))
                if conflict is not None:
                    raise BookingConflictError("Selected time is no longer available")

            old_start = booking.starts_at
            old_end = booking.ends_at
            booking.starts_at = starts_at_utc
            booking.ends_at = ends_at
            booking.reserved_starts_at = reserved_start
            booking.reserved_ends_at = reserved_end
            booking.updated_at = datetime.now(timezone.utc)

            session.add(BookingHistory(
                organization_id=organization_id,
                booking_id=booking.id,
                actor_user_id=actor_user_id,
                action="RESCHEDULED",
                reason=None,
                from_starts_at=old_start,
                from_ends_at=old_end,
                to_starts_at=starts_at_utc,
                to_ends_at=ends_at,
            ))
            session.add(NotificationOutbox(
                organization_id=organization_id,
                event_type="booking.rescheduled",
                channel=booking.source.value,
                payload=json.dumps({"booking_id": booking.id, "starts_at": starts_at_utc.isoformat()}, separators=(",", ":")),
                status="PENDING",
                attempts=0,
            ))
            session.add(AuditLog(
                organization_id=organization_id,
                actor_user_id=actor_user_id,
                action="booking.rescheduled",
                entity_type="booking",
                entity_id=str(booking.id),
                details=json.dumps({"from": old_start.isoformat(), "to": starts_at_utc.isoformat()}, separators=(",", ":")),
            ))
            session.flush()
            session.refresh(booking)
            return booking
    except IntegrityError as exc:
        raise BookingConflictError("Booking conflicts with an existing reservation") from exc


def _begin_if_needed(session: Session):
    if session.in_transaction():
        return nullcontext()
    return session.begin()


def cancel_booking(
    session: Session,
    *,
    booking_id: int,
    reason: str | None,
    authenticated_tenant: dict,
) -> Booking:
    organization_id = int(authenticated_tenant["organization_id"])
    actor_user_id = authenticated_tenant.get("user_id")

    with _begin_if_needed(session):
        booking = session.scalar(select(Booking).where(
            Booking.id == booking_id,
            Booking.organization_id == organization_id,
            Booking.status.in_([BookingStatus.PENDING, BookingStatus.CONFIRMED]),
        ))
        if booking is None:
            raise BookingNotFoundError("Booking not found")
        branch = session.get(Branch, booking.branch_id)
        if branch is None or branch.organization_id != organization_id:
            raise BookingPermissionError("Booking branch is outside this organization")
        if tenant_branch := authenticated_tenant.get("branch_id"):
            if tenant_branch != branch.id:
                raise BookingPermissionError("Booking branch is outside the authenticated scope")
        if not _has_membership(session, organization_id, actor_user_id, branch.id):
            raise BookingPermissionError("Authenticated user has no access to this branch")

        clean_reason = reason.strip()[:500] if reason and reason.strip() else None
        booking.status = BookingStatus.CANCELLED
        booking.cancellation_reason = clean_reason
        booking.updated_at = datetime.now(timezone.utc)
        session.add(BookingHistory(
            organization_id=organization_id,
            booking_id=booking.id,
            actor_user_id=actor_user_id,
            action="CANCELLED",
            reason=clean_reason,
            from_starts_at=booking.starts_at,
            from_ends_at=booking.ends_at,
        ))
        session.add(NotificationOutbox(
            organization_id=organization_id,
            event_type="booking.cancelled",
            channel=booking.source.value,
            payload=json.dumps({"booking_id": booking.id, "reason": clean_reason}, separators=(",", ":")),
            status="PENDING",
            attempts=0,
        ))
        session.add(AuditLog(
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            action="booking.cancelled",
            entity_type="booking",
            entity_id=str(booking.id),
            details=json.dumps({"reason": clean_reason}, separators=(",", ":")),
        ))
        session.flush()
        session.refresh(booking)
        return booking
