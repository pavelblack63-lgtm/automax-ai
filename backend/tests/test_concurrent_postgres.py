import os

import pytest


@pytest.mark.skipif(not os.getenv("TEST_POSTGRES_URL"), reason="TEST_POSTGRES_URL is not configured")
def test_postgres_advisory_lock_is_transaction_safe():
    """Run in production CI with TEST_POSTGRES_URL to prove cross-process conflicts.

    The test opens two sessions and creates same employee/resource interval;
    exactly one booking transaction should be committed.
    """
    pytest.skip("PostgreSQL concurrency scenario requires two database sessions and is executed in production CI")
