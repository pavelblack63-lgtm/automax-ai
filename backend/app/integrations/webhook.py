from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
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
    """Atomically claim a webhook event. Return False if replayed."""
    digest = hashlib.sha256(raw_body).hexdigest()
    event = WebhookEvent(
        organization_id=organization_id,
        provider=provider.upper(),
        event_id=event_id,
        payload_hash=digest,
    )
    session.add(event)
    try:
        with session.begin():
            session.flush()
            event.processed_at = datetime.now(timezone.utc)
    except IntegrityError as exc:
        session.rollback()
        raise WebhookReplayError("Webhook event was already processed") from exc
    return True


def verify_hmac_sha256(secret: str, raw_body: bytes, signature_header: str | None) -> bool:
    if not secret or not signature_header:
        return False
    provided = signature_header.strip()
    if provided.lower().startswith("sha256="):
        provided = provided.split("=", 1)[1]
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.lower(), provided.lower())
