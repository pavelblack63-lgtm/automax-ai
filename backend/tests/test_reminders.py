from datetime import datetime, time, timedelta, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.bookings.models import Booking, BookingSource, BookingStatus
from app.notifications.models import NotificationOutbox
from app.notifications.reminders import process_reminders
from app.tenants.models import Base, Organization, Branch
import app.clients.models
import app.services.models
import app.employees.models
import app.resources.models


def setup_booking():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = Session(engine, expire_on_commit=False)
    org = Organization(name="Org", timezone="UTC", is_active=True)
    session.add(org)
    session.flush()
    branch = Branch(organization_id=org.id, name="Main", timezone="UTC", is_active=True)
    session.add(branch)
    session.flush()

    # Client and service foreign keys are intentionally not loaded in this unit fixture.
    now = datetime(2026, 12, 21, 10, tzinfo=timezone.utc)
    booking = Booking(
        organization_id=org.id,
        branch_id=branch.id,
        client_id=1,
        service_id=1,
        starts_at=now + timedelta(hours=24),
        ends_at=now + timedelta(hours=25),
        reserved_starts_at=now + timedelta(hours=24),
        reserved_ends_at=now + timedelta(hours=25),
        status=BookingStatus.CONFIRMED,
        source=BookingSource.ADMIN,
    )
    session.add(booking)
    session.commit()
    return engine, session, booking


def test_reminder_is_created_once_for_each_window():
    engine, session, booking = setup_booking()
    try:
        now = datetime(2026, 12, 21, 10, tzinfo=timezone.utc)
        first = process_reminders(session, now)
        second = process_reminders(session, now)
        assert first["created"] == 1
        assert second["created"] == 0
        assert session.scalar(select(NotificationOutbox.event_type).where(NotificationOutbox.event_type == "booking.reminder.24h").limit(1)) == "booking.reminder.24h"
    finally:
        session.close()
        engine.dispose()
