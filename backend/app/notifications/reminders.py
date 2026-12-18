from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.bookings.models import Booking, BookingStatus
from app.notifications.models import NotificationOutbox

REMINDER_KINDS = (24, 3, 1)


def process_reminders(session: Session, now: datetime | None = None) -> dict:
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    created = 0

    for kind_hours in REMINDER_KINDS:
        window_start = now + timedelta(hours=kind_hours) - timedelta(minutes=5)
        window_end = now + timedelta(hours=kind_hours) + timedelta(minutes=5)
        bookings = session.scalars(select(Booking).where(
            Booking.status.in_([BookingStatus.PENDING, BookingStatus.CONFIRMED]),
            Booking.starts_at >= window_start,
            Booking.starts_at <= window_end,
        )).all()

        for booking in bookings:
            event_type = f"booking.reminder.{kind_hours}h"
            existing = session.scalar(select(NotificationOutbox.id).where(
                NotificationOutbox.organization_id == booking.organization_id,
                NotificationOutbox.event_type == event_type,
                NotificationOutbox.payload == json.dumps({"booking_id": booking.id}, separators=(",", ":")),
            ).limit(1))
            if existing is not None:
                continue
            session.add(NotificationOutbox(
                organization_id=booking.organization_id,
                event_type=event_type,
                channel=booking.source.value,
                payload=json.dumps({"booking_id": booking.id}, separators=(",", ":")),
                status="PENDING",
                attempts=0,
            ))
            created += 1

    session.commit()
    return {"created": created}
