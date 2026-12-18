"""Simple scheduler entrypoint for notification outbox."""
from time import sleep

from app.core.database import SessionLocal
from app.notifications.worker import process_pending


def sender(row) -> None:
    """Transport hook. Connect Telegram/MAX adapters here after credentials exist.

    The row is kept in PENDING/RETRY until the real adapter reports success.
    """
    if row.channel not in {"TELEGRAM", "MAX", "ADMIN"}:
        raise ValueError("Unknown delivery channel")


def main_once() -> dict:
    session = SessionLocal()
    try:
        return process_pending(session, sender)
    finally:
        session.close()


def run_forever(interval_seconds: int = 30) -> None:
    while True:
        main_once()
        sleep(interval_seconds)


if __name__ == "__main__":
    print(main_once())
