from __future__ import annotations

import os

from cryptography.fernet import Fernet, InvalidToken


def _cipher() -> Fernet:
    key = os.getenv("MESSENGER_FERNET_KEY") or os.getenv("PII_FERNET_KEY")
    if not key:
        raise RuntimeError("MESSENGER_FERNET_KEY or PII_FERNET_KEY is not configured")
    try:
        return Fernet(key.encode() if isinstance(key, str) else key)
    except (ValueError, TypeError) as exc:
        raise RuntimeError("Invalid Fernet key") from exc


def encrypt_secret(value: str) -> bytes:
    return _cipher().encrypt(value.encode("utf-8"))


def decrypt_secret(token: bytes) -> str:
    try:
        return _cipher().decrypt(token).decode("utf-8")
    except InvalidToken as exc:
        raise RuntimeError("Messenger secret cannot be decrypted") from exc
