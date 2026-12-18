from __future__ import annotations

from datetime import datetime, timedelta, timezone
import random

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.notifications.models import NotificationOutbox

MAX_ATTEMPTS = 5


class OutboxSendError(Exception):
    pass


class OutboxTransportUnavailable(OutboxSendError):
    """No transport is configured, so no delivery was attempted."""


def next_attempt(attempts: int) -> datetime:
    base_seconds = 30 * (2 ** max(0, attempts - 1))
    jitter_seconds = random.randint(0, 15)
    return datetime.now(timezone.utc) + timedelta(seconds=base_seconds + jitter_seconds)


def process_pending(session: Session, sender) -> dict:
    """Claim and process due outbox rows.

    sender(row) performs the real channel delivery and must be idempotent.
    On success the row becomes DELIVERED. On failure it gets exponential backoff,
    or FAILED after MAX_ATTEMPTS.
    """
    now = datetime.now(timezone.utc)
    due = session.scalars(select(NotificationOutbox).where(
        NotificationOutbox.status.in_(["PENDING", "RETRY"]),
        (NotificationOutbox.next_attempt_at.is_(None)) | (NotificationOutbox.next_attempt_at <= now),
        NotificationOutbox.attempts < MAX_ATTEMPTS,
    ).order_by(NotificationOutbox.created_at).limit(50).with_for_update(skip_locked=True)).all()

    processed = 0
    delivered = 0
    failed = 0
    for row in due:
        row.status = "PROCESSING"
        row.attempts += 1
        session.flush()
        processed += 1
        try:
            sender(row)
            row.status = "DELIVERED"
            row.last_error = None
            row.next_attempt_at = None
            delivered += 1
        except OutboxTransportUnavailable as exc:
            row.attempts -= 1
            row.status = "RETRY"
            row.next_attempt_at = datetime.now(timezone.utc) + timedelta(minutes=5)
            row.last_error = str(exc)
            failed += 1
        except Exception as exc:
            if row.attempts >= MAX_ATTEMPTS:
                row.status = "FAILED"
                row.next_attempt_at = None
            else:
                row.status = "RETRY"
                row.next_attempt_at = next_attempt(row.attempts)
            row.last_error = f"{type(exc).__name__}: {str(exc)[:500]}"
            failed += 1
        session.flush()
    session.commit()
    return {"processed": processed, "delivered": delivered, "failed": failed}
