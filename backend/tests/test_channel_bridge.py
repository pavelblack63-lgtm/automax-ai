from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.clients.models import Client, ClientIdentity
from app.integrations.channel_identity import booking_belongs_to_channel_client
from app.tenants.models import Base, Organization


def test_channel_identity_prevents_cross_client_booking_access():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = Session(engine, expire_on_commit=False)
    org = Organization(name="Org", timezone="UTC", is_active=True)
    session.add(org)
    session.flush()
    client = Client(organization_id=org.id, name="User")
    session.add(client)
    session.flush()
    session.add(ClientIdentity(organization_id=org.id, client_id=client.id, channel="TELEGRAM", external_id="12345"))
    session.commit()

    assert not booking_belongs_to_channel_client(
        session,
        organization_id=org.id,
        channel="TELEGRAM",
        external_id="999",
        booking_id=987,
    )
    session.close()
    engine.dispose()
