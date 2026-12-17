from app.bookings.models import Booking, BookingSource, BookingStatus


def test_booking_statuses_are_complete():
    assert {s.value for s in BookingStatus} == {"PENDING", "CONFIRMED", "CANCELLED", "COMPLETED", "NO_SHOW"}


def test_booking_sources_are_complete():
    assert {s.value for s in BookingSource} == {"TELEGRAM", "MAX", "ADMIN"}
