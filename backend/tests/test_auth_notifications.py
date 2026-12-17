from app.auth.models import Role
from app.notifications.models import NotificationOutbox, WebhookEvent


def test_roles():
    assert {r.value for r in Role} == {"SUPER_ADMIN", "OWNER", "ADMIN", "MANAGER", "VIEWER"}


def test_outbox_and_webhook_types_exist():
    assert NotificationOutbox.__tablename__ == "notification_outbox"
    assert WebhookEvent.__tablename__ == "webhook_events"
