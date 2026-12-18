"""Simple scheduler entrypoint for notification outbox."""
from time import sleep

from app.core.database import SessionLocal
from app.notifications.worker import OutboxTransportUnavailable, process_pending
from app.notifications.reminders import process_reminders


def sender(row) -> None:
    """Do not acknowledge notifications before a real transport is wired."""
    if row.channel not in {"TELEGRAM", "MAX", "ADMIN"}:
        raise ValueError("Unknown delivery channel")
    raise OutboxTransportUnavailable("Delivery transport is not configured")


def main_once() -> dict:
    session = SessionLocal()
    try:
        reminder_result = process_reminders(session)
        delivery_result = process_pending(session, sender)
        return {**reminder_result, **delivery_result}
    finally:
        session.close()


def run_forever(interval_seconds: int = 30) -> None:
    while True:
        main_once()
        sleep(interval_seconds)


if __name__ == "__main__":
    print(main_once())
