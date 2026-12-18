import hashlib
import hmac

from app.integrations.webhook import verify_hmac_sha256


def test_hmac_signature_accepts_sha256_prefix():
    secret = "test-webhook-secret"
    body = b'{"event_id":"1"}'
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert verify_hmac_sha256(secret, body, f"sha256={digest}")


def test_hmac_signature_rejects_wrong_or_missing():
    body = b'{"event_id":"1"}'
    assert not verify_hmac_sha256("test-secret", body, None)
    assert not verify_hmac_sha256("test-secret", body, "sha256=" + "0" * 64)
