from datetime import datetime, timedelta, timezone

import pytest

from app.bookings.service import (
    BookingConflictError,
    BookingEngine,
    BookingInterval,
    BookingNotFoundError,
    intervals_overlap,
)

TZ = timezone.utc


def interval(hour: int, minutes: int = 60):
    start = datetime(2026, 1, 10, hour, tzinfo=TZ)
    return BookingInterval(start, start + timedelta(minutes=minutes))


def test_adjacent_intervals_do_not_overlap():
    assert not intervals_overlap(interval(10), interval(11))


def test_same_employee_and_resource_is_rejected():
    engine = BookingEngine()
    engine.create(1, interval(10), ("employee:1", "resource:1"))
    with pytest.raises(BookingConflictError):
        engine.create(2, interval(10, 30), ("employee:1", "resource:1"))


def test_resource_conflict_is_rejected_when_employee_is_free():
    engine = BookingEngine()
    engine.create(1, interval(10), ("employee:1", "resource:1"))
    with pytest.raises(BookingConflictError):
        engine.create(2, interval(10), ("employee:2", "resource:1"))


def test_failed_reschedule_keeps_old_booking():
    engine = BookingEngine()
    engine.create(1, interval(10), ("employee:1", "resource:1"))
    engine.create(2, interval(12), ("employee:2", "resource:2"))
    with pytest.raises(BookingConflictError):
        engine.reschedule(1, interval(12), ("employee:2", "resource:2"))
    # Old booking remains available for cancellation.
    engine.cancel(1)


def test_cancel_releases_all_resources():
    engine = BookingEngine()
    engine.create(1, interval(10), ("employee:1", "resource:1"))
    engine.cancel(1)
    engine.create(2, interval(10), ("employee:1", "resource:1"))


def test_cancel_unknown_booking():
    with pytest.raises(BookingNotFoundError):
        BookingEngine().cancel(999)
