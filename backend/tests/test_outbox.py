from datetime import datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.notifications.models import NotificationOutbox
from app.notifications.worker import MAX_ATTEMPTS, process_pending
from app.tenants.models import Base, Organization


def setup_db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = Session(engine, expire_on_commit=False)
    org = Organization(name="Org", timezone="UTC", is_active=True)
    session.add(org)
    session.flush()
    row = NotificationOutbox(
        organization_id=org.id,
        event_type="booking.created",
        channel="ADMIN",
        payload='{"booking_id":1}',
        status="PENDING",
        attempts=0,
    )
    session.add(row)
    session.commit()
    return engine, session, row


def test_outbox_delivers_once():
    engine, session, row = setup_db()
    sent = []
    try:
        result = process_pending(session, lambda item: sent.append(item.id))
        session.refresh(row)
        assert sent == [row.id]
        assert row.status == "DELIVERED"
        assert row.attempts == 1
        assert result == {"processed": 1, "delivered": 1, "failed": 0}

        second = process_pending(session, lambda item: sent.append(item.id))
        assert second["processed"] == 0
        assert sent == [row.id]
    finally:
        session.close()
        engine.dispose()


def test_outbox_retries_then_fails():
    engine, session, row = setup_db()
    try:
        row.attempts = MAX_ATTEMPTS - 1
        row.status = "PENDING"
        session.commit()

        def fail(_item):
            raise RuntimeError("delivery unavailable")

        result = process_pending(session, fail)
        session.refresh(row)
        assert row.status == "FAILED"
        assert row.attempts == MAX_ATTEMPTS
        assert row.last_error.startswith("RuntimeError:")
        assert result["failed"] == 1
    finally:
        session.close()
        engine.dispose()
