from app.integrations.models import MessengerConnection


def test_messenger_connection_has_real_status_fields():
    assert hasattr(MessengerConnection, "is_active")
    assert hasattr(MessengerConnection, "last_event_at")
    assert hasattr(MessengerConnection, "last_error")
    assert hasattr(MessengerConnection, "token_enc")
