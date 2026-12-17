from dataclasses import dataclass
from datetime import datetime


class BookingConflictError(Exception):
    pass


class BookingNotFoundError(Exception):
    pass


@dataclass(frozen=True)
class BookingInterval:
    starts_at: datetime
    ends_at: datetime


def intervals_overlap(a: BookingInterval, b: BookingInterval) -> bool:
    """Half-open intervals: [start, end), so adjacent intervals do not conflict."""
    return a.starts_at < b.ends_at and b.starts_at < a.ends_at


class BookingEngine:
    """In-memory proof-of-concept reservation engine. Production storage must enforce
    the same invariants inside one database transaction.
    """

    def __init__(self) -> None:
        self._confirmed: dict[tuple[str, int], BookingInterval] = {}

    def create(self, booking_id: int, interval: BookingInterval, resource_keys: tuple[str, ...]) -> None:
        if interval.ends_at <= interval.starts_at:
            raise ValueError("ends_at must be after starts_at")

        for resource_key in resource_keys:
            existing = self._confirmed.get((resource_key, booking_id))
            if existing is not None:
                continue

            for (key, _id), booked in self._confirmed.items():
                if key == resource_key and intervals_overlap(booked, interval):
                    raise BookingConflictError("Employee or resource is already booked")

        for resource_key in resource_keys:
            self._confirmed[(resource_key, booking_id)] = interval

    def reschedule(self, booking_id: int, interval: BookingInterval, resource_keys: tuple[str, ...]) -> None:
        old_keys = [(key, bid) for (key, bid) in self._confirmed if bid == booking_id]
        if not old_keys:
            raise BookingNotFoundError("Booking not found")

        old = {key: self._confirmed.pop(key) for key in old_keys}
        try:
            self.create(booking_id, interval, resource_keys)
        except Exception:
            self._confirmed.update(old)
            raise

    def cancel(self, booking_id: int) -> None:
        keys = [(key, bid) for (key, bid) in self._confirmed if bid == booking_id]
        if not keys:
            raise BookingNotFoundError("Booking not found")
        for key in keys:
            del self._confirmed[key]
