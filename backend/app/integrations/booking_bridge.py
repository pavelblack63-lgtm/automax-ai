from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.bookings.models import Booking, BookingSource
from app.integrations.channel_identity import booking_belongs_to_channel_client
from app.bookings.service import (
    CreateBooking,
    cancel_booking,
    create_booking,
    reschedule_booking,
)


class ChannelBookingService:
    """Channel-neutral bridge for Telegram/MAX adapters.

    The bridge has no availability or reservation rules of its own: it passes
    the server-authorized tenant to the transactional Booking Engine.
    """

    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        organization_id: int,
        branch_id: int,
        client_id: int,
        service_id: int,
        employee_id: int | None,
        resource_id: int | None,
        starts_at: datetime,
        channel: str,
        actor_user_id: int | None = None,
    ) -> Booking:
        channel_source = BookingSource.TELEGRAM if channel.lower() == "telegram" else BookingSource.MAX
        tenant = {
            "organization_id": organization_id,
            "user_id": actor_user_id,
            "branch_id": branch_id,
        }
        return create_booking(
            self.session,
            CreateBooking(
                branch_id=branch_id,
                service_id=service_id,
                client_id=client_id,
                employee_id=employee_id,
                resource_id=resource_id,
                starts_at=starts_at,
                source=channel_source,
            ),
            authenticated_tenant=tenant,
        )

    def reschedule(self, *, booking_id: int, starts_at: datetime, organization_id: int, branch_id: int, channel: str, external_id: str) -> Booking:
        if not booking_belongs_to_channel_client(self.session, organization_id=organization_id, channel=channel, external_id=external_id, booking_id=booking_id):
            raise ValueError("Booking belongs to another client")
        return reschedule_booking(
            self.session,
            booking_id=booking_id,
            starts_at=starts_at,
            authenticated_tenant={"organization_id": organization_id, "user_id": None, "branch_id": branch_id},
        )

    def cancel(self, *, booking_id: int, reason: str | None, organization_id: int, branch_id: int, channel: str, external_id: str) -> Booking:
        if not booking_belongs_to_channel_client(self.session, organization_id=organization_id, channel=channel, external_id=external_id, booking_id=booking_id):
            raise ValueError("Booking belongs to another client")
        return cancel_booking(
            self.session,
            booking_id=booking_id,
            reason=reason,
            authenticated_tenant={"organization_id": organization_id, "user_id": None, "branch_id": branch_id},
        )
