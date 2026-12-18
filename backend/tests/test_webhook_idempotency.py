import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.notifications.models import WebhookEvent
from app.tenants.models import Base, Organization


def test_webhook_event_is_unique_per_tenant_and_provider():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = Session(engine, expire_on_commit=False)
    org = Organization(name="Org", timezone="UTC", is_active=True)
    session.add(org)
    session.flush()
    session.add(WebhookEvent(organization_id=org.id, provider="MAX", event_id="evt-1", payload_hash="hash-one"))
    session.commit()

    session.add(WebhookEvent(organization_id=org.id, provider="MAX", event_id="evt-1", payload_hash="hash-replayed"))
    with pytest.raises(IntegrityError):
        session.commit()

    session.close()
    engine.dispose()
