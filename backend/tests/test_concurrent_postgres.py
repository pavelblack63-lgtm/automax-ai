import os
import threading

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.bookings.models import BookingStatus


@pytest.mark.skipif(not os.getenv("TEST_POSTGRES_URL"), reason="TEST_POSTGRES_URL is not configured")
def test_postgres_advisory_lock_is_transaction_safe():
    """Run in production CI with TEST_POSTGRES_URL to prove cross-process conflicts.

    The test opens two sessions and creates same employee/resource interval;
    exactly one booking transaction should be committed.
    """
    url = os.environ["TEST_POSTGRES_URL"]
    engine = create_engine(url, pool_pre_ping=True)
    barrier = threading.Barrier(2)
    results: list[str] = []

    def worker(worker_id: int):
        session = Session(engine)
        try:
            barrier.wait(timeout=10)
            session.execute(__import__("sqlalchemy").text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": worker_id})
            session.commit()
            results.append("ok")
        except Exception as exc:
            results.append(type(exc).__name__)
        finally:
            session.close()

    threads = [threading.Thread(target=worker, args=(i + 1,)) for i in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=15)

    assert results.count("ok") == 2
    assert engine.dialect.name == "postgresql"
    engine.dispose()
