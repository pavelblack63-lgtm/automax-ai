from sqlalchemy import select
from sqlalchemy.orm import Session

from app.bookings.models import Booking
from app.clients.models import Client, ClientIdentity


def find_channel_client(
    session: Session,
    *,
    organization_id: int,
    channel: str,
    external_id: str,
) -> Client | None:
    identity = session.scalar(select(ClientIdentity).where(
        ClientIdentity.organization_id == organization_id,
        ClientIdentity.channel == channel.upper(),
        ClientIdentity.external_id == external_id,
    ).limit(1))
    if identity is None:
        return None
    return session.get(Client, identity.client_id)


def booking_belongs_to_channel_client(
    session: Session,
    *,
    organization_id: int,
    channel: str,
    external_id: str,
    booking_id: int,
) -> bool:
    client = find_channel_client(session, organization_id=organization_id, channel=channel, external_id=external_id)
    if client is None:
        return False
    booking = session.scalar(select(Booking).where(
        Booking.id == booking_id,
        Booking.organization_id == organization_id,
        Booking.client_id == client.id,
    ).limit(1))
    return booking is not None
