from datetime import datetime, timedelta, timezone
import os

from jose import JWTError, jwt

ALGORITHM = "HS256"
TOKEN_TTL_MINUTES = 30


def issue_access_token(user_id: int) -> str:
    secret = os.getenv("SECRET_KEY")
    if not secret or secret == "change-me-in-production":
        raise RuntimeError("A strong SECRET_KEY must be configured")
    expires = datetime.now(timezone.utc) + timedelta(minutes=TOKEN_TTL_MINUTES)
    return jwt.encode({"sub": str(user_id), "exp": expires}, secret, algorithm=ALGORITHM)


def decode_access_token(token: str) -> int:
    secret = os.getenv("SECRET_KEY")
    if not secret or secret == "change-me-in-production":
        raise RuntimeError("A strong SECRET_KEY must be configured")
    try:
        payload = jwt.decode(token, secret, algorithms=[ALGORITHM])
        subject = payload.get("sub")
        if subject is None:
            raise JWTError("Missing subject")
        return int(subject)
    except (JWTError, TypeError, ValueError) as exc:
        raise ValueError("Invalid or expired access token") from exc
