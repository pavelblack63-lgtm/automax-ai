import os

import pytest
from cryptography.fernet import Fernet

from app.integrations.secrets import decrypt_secret, encrypt_secret


def test_messenger_secret_round_trip(monkeypatch):
    key = Fernet.generate_key().decode()
    monkeypatch.setenv("MESSENGER_FERNET_KEY", key)
    encrypted = encrypt_secret("telegram-or-max-secret")
    assert encrypted != b"telegram-or-max-secret"
    assert decrypt_secret(encrypted) == "telegram-or-max-secret"


def test_messenger_secret_requires_key(monkeypatch):
    monkeypatch.delenv("MESSENGER_FERNET_KEY", raising=False)
    monkeypatch.delenv("PII_FERNET_KEY", raising=False)
    with pytest.raises(RuntimeError):
        encrypt_secret("secret")
