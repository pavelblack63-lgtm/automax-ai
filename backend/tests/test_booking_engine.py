from datetime import datetime, timedelta, timezone

from app.bookings.service import intervals_overlap

UTC = timezone.utc


def interval(hour: int, minutes: int = 60):
    start = datetime(2026, 12, 21, hour, tzinfo=UTC)
    return start, start + timedelta(minutes=minutes)


def test_adjacent_intervals_are_not_conflicting():
    a_start, a_end = interval(10)
    b_start, b_end = interval(11)
    assert not intervals_overlap(a_start, a_end, b_start, b_end)


def test_intersecting_intervals_conflict():
    a_start, a_end = interval(10, 60)
    b_start, b_end = interval(10, 30)
    assert intervals_overlap(a_start, a_end, b_start, b_end)
