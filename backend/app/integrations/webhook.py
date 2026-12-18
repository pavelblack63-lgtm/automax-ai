from __future__ import annotations

import hashlib
import hmac

from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.notifications.models import WebhookEvent


class WebhookReplayError(Exception):
    pass


class WebhookSignatureError(Exception):
    pass


def process_webhook_event(
    session: Session,
    *,
    organization_id: int,
    provider: str,
    event_id: str,
    raw_body: bytes,
) -> bool:
    """Record a receipt within the caller's transaction; reject duplicate IDs."""
    dialect = session.get_bind(mapper=WebhookEvent).dialect.name
    if dialect == "postgresql":
        insert = postgresql_insert
    elif dialect == "sqlite":
        insert = sqlite_insert
    else:
        raise RuntimeError(f"Unsupported webhook database: {dialect}")

    statement = insert(WebhookEvent).values(
        organization_id=organization_id,
        provider=provider.upper(),
        event_id=event_id,
        payload_hash=hashlib.sha256(raw_body).hexdigest(),
    ).on_conflict_do_nothing(
        index_elements=["organization_id", "provider", "event_id"],
    ).returning(WebhookEvent.id)
    if session.scalar(statement) is None:
        raise WebhookReplayError("Webhook event was already received")
    return True


def verify_hmac_sha256(secret: str, raw_body: bytes, signature_header: str | None) -> bool:
    if not secret or not signature_header:
        return False
    provided = signature_header.strip()
    if provided.lower().startswith("sha256="):
        provided = provided.split("=", 1)[1]
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.lower(), provided.lower())
