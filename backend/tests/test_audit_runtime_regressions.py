from datetime import datetime, timezone
import os
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.auth.models import Membership, Role, User
from app.auth.passwords import hash_password
from app.bookings.models import Booking, BookingSource, BookingStatus
from app.branches.models import Branch
from app.clients.models import ClientIdentity
from app.integrations.models import MessengerConnection
from app.integrations.secrets import encrypt_secret
from app.integrations.webhook import WebhookReplayError, process_webhook_event
from app.notifications.models import WebhookEvent
from app.notifications.scheduler import sender
from app.notifications.worker import process_pending
from app.tenants.models import Organization
from test_e2e_flow import e2e_client
from test_outbox import setup_db

def staff_headers(http, organization_id, email="owner@e2e.test", password="e2e-owner-password"):
    login = http.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    return {"Authorization": "Bearer " + login.json()["access_token"], "X-Organization-ID": str(organization_id)}

def request_db(http):
    from app.core.database import get_db
    return http.app.dependency_overrides[get_db]()

def test_calendar_loads_available_slots_for_a_selected_service(e2e_client):
    http, ids = e2e_client
    response = http.get("/api/v1/calendar", headers=staff_headers(http, ids["org"]), params={
        "branch_id": ids["branch"],
        "service_id": ids["service"],
        "employee_id": ids["employee"],
        "resource_id": ids["resource"],
        "date_from": "2026-12-21T08:00:00Z",
        "date_to": "2026-12-21T12:00:00Z",
    })
    assert response.status_code == 200, response.text
    assert response.json()["slots"]

def test_channel_booking_lookup_requires_staff_and_respects_branch_scope(e2e_client):
    http, ids = e2e_client
    fixture = request_db(http)
    session = next(fixture)
    try:
        extra = Branch(organization_id=ids["org"], name="Accessible branch", timezone="UTC", is_active=True)
        restricted = Branch(organization_id=ids["org"], name="Restricted branch", timezone="UTC", is_active=True)
        viewer = User(email="viewer@e2e.test", password_hash=hash_password("e2e-viewer-password"), is_active=True)
        session.add_all([extra, restricted, viewer])
        session.flush()
        allowed = {ids["branch"], extra.id}
        target_branches = (*allowed, restricted.id)
        restricted_id = restricted.id
        session.add_all([
            ClientIdentity(organization_id=ids["org"], client_id=ids["client"], channel="TELEGRAM", external_id="fixture-client"),
            Membership(organization_id=ids["org"], branch_id=ids["branch"], user_id=viewer.id, role=Role.VIEWER.value),
            Membership(organization_id=ids["org"], branch_id=extra.id, user_id=viewer.id, role=Role.VIEWER.value),
        ])
        start = datetime(2026, 12, 21, 10, tzinfo=timezone.utc)
        end = datetime(2026, 12, 21, 11, tzinfo=timezone.utc)
        for branch_id in target_branches:
            session.add(Booking(
                organization_id=ids["org"], branch_id=branch_id, client_id=ids["client"], service_id=ids["service"],
                starts_at=start, ends_at=end, reserved_starts_at=start, reserved_ends_at=end,
                status=BookingStatus.CONFIRMED, source=BookingSource.TELEGRAM,
            ))
        session.commit()
    finally:
        fixture.close()

    url = "/api/v1/channel/telegram/clients/fixture-client/bookings"
    assert http.get(url).status_code == 401
    owner = http.get(url, headers=staff_headers(http, ids["org"]))
    assert owner.status_code == 200
    assert {row["branch_id"] for row in owner.json()} == set(target_branches)
    headers = staff_headers(http, ids["org"], "viewer@e2e.test", "e2e-viewer-password")
    viewer = http.get(url, headers=headers)
    assert viewer.status_code == 200
    assert {row["branch_id"] for row in viewer.json()} == allowed
    booking_list = http.get("/api/v1/bookings", headers=headers)
    assert booking_list.status_code == 200
    assert {row["branch_id"] for row in booking_list.json()} == allowed
    calendar = http.get("/api/v1/calendar", headers=headers, params={
        "branch_id": restricted_id,
        "date_from": "2026-12-21T08:00:00Z",
        "date_to": "2026-12-21T12:00:00Z",
    })
    assert calendar.status_code == 403

def test_webhook_stores_one_receipt_and_does_not_claim_to_process_booking(e2e_client, monkeypatch):
    http, ids = e2e_client
    monkeypatch.setenv("MESSENGER_FERNET_KEY", Fernet.generate_key().decode())
    fixture = request_db(http)
    session = next(fixture)
    try:
        session.add(MessengerConnection(
            organization_id=ids["org"], branch_id=ids["branch"], provider="TELEGRAM",
            token_enc=encrypt_secret("unused-test-token"), webhook_secret_enc=encrypt_secret("fixture-secret"), is_active=True,
        ))
        session.commit()
    finally:
        fixture.close()

    path = "/api/v1/integrations/telegram/webhook"
    headers = {"X-Telegram-Bot-Api-Secret-Token": "fixture-secret"}
    assert http.post(path, headers=headers, json=[]).status_code == 400
    assert http.post(path, headers=headers, json={"update_id": True}).status_code == 400
    first = http.post(path, headers=headers, json={"update_id": 0})
    duplicate = http.post(path, headers=headers, json={"update_id": 0})
    assert first.status_code == duplicate.status_code == 200
    assert first.json() == {"status": "accepted", "processed": False}
    assert duplicate.json() == {"status": "duplicate", "processed": False}

    fixture = request_db(http)
    session = next(fixture)
    try:
        receipts = session.scalars(select(WebhookEvent)).all()
        assert [(receipt.organization_id, receipt.event_id, receipt.processed_at) for receipt in receipts] == [(ids["org"], "0", None)]
        assert session.scalar(select(MessengerConnection)).last_event_at is not None
        process_webhook_event(session, organization_id=ids["org"], provider="TELEGRAM", event_id="rolled-back", raw_body=b"{}")
        session.rollback()
        assert session.scalar(select(WebhookEvent.id).where(WebhookEvent.event_id == "rolled-back")) is None
    finally:
        fixture.close()

@pytest.mark.parametrize("channel", ["TELEGRAM", "MAX", "ADMIN"])
def test_unconfigured_transport_defers_delivery_without_spending_an_attempt(channel):
    engine, session, row = setup_db()
    try:
        row.channel = channel
        session.commit()
        result = process_pending(session, sender)
        session.refresh(row)
        assert result["delivered"] == 0
        assert row.status == "RETRY"
        assert row.attempts == 0
        assert row.next_attempt_at is not None
        assert row.last_error == "Delivery transport is not configured"
        assert process_pending(session, sender)["processed"] == 0
    finally:
        session.close()
        engine.dispose()


@pytest.mark.skipif(not os.getenv("TEST_POSTGRES_URL"), reason="TEST_POSTGRES_URL is not configured")
def test_postgres_webhook_receipt_conflict_preserves_transaction():
    engine = create_engine(os.environ["TEST_POSTGRES_URL"])
    try:
        with Session(engine) as session:
            org = Organization(name=f"webhook-regression-{uuid4()}", timezone="UTC", is_active=True)
            session.add(org)
            session.flush()
            org_id = org.id
            payload = dict(organization_id=org_id, provider="TELEGRAM", event_id="fixture", raw_body=b"{}")
            assert process_webhook_event(session, **payload)
            with pytest.raises(WebhookReplayError):
                process_webhook_event(session, **payload)
            assert session.scalar(select(WebhookEvent.id).where(WebhookEvent.organization_id == org_id)) is not None
            session.rollback()
            assert session.scalar(select(WebhookEvent.id).where(WebhookEvent.organization_id == org_id)) is None
    finally:
        engine.dispose()
