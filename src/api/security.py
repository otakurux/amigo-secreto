"""Emisión y verificación de JWT."""

import os
from datetime import datetime, timedelta, timezone
import jwt

ALGORITHM = "HS256"


def _secret() -> str:
    s = os.getenv("JWT_SECRET", "").strip()
    if not s:
        raise RuntimeError("Falta JWT_SECRET en .env")
    return s


def create_participant_token(usuario: str, expires_minutes: int = 60 * 24) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": usuario, "scope": "participant",
         "iat": now, "exp": now + timedelta(minutes=expires_minutes)},
        _secret(), algorithm=ALGORITHM,
    )


def create_admin_token(expires_minutes: int = 60 * 8) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": "admin", "scope": "admin",
         "iat": now, "exp": now + timedelta(minutes=expires_minutes)},
        _secret(), algorithm=ALGORITHM,
    )


def decode_token(token: str) -> dict:
    return jwt.decode(token, _secret(), algorithms=[ALGORITHM])