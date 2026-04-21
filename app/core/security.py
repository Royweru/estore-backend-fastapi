from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import uuid4

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import get_settings
from app.models import UserRole

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return cast(str, pwd_context.hash(password))


def verify_password(password: str, password_hash: str) -> bool:
    return cast(bool, pwd_context.verify(password, password_hash))


def generate_token_id() -> str:
    return str(uuid4())


def _build_token(payload: dict[str, str], expires_delta: timedelta) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    to_encode = {
        **payload,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    token = jwt.encode(to_encode, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return cast(str, token)


def create_access_token(user_id: str, role: UserRole) -> str:
    settings = get_settings()
    return _build_token(
        {
            "sub": user_id,
            "role": role.value,
            "type": "access",
        },
        timedelta(minutes=settings.access_token_ttl_min),
    )


def create_refresh_token(user_id: str, token_id: str) -> str:
    settings = get_settings()
    return _build_token(
        {
            "sub": user_id,
            "jti": token_id,
            "type": "refresh",
        },
        timedelta(days=settings.refresh_token_ttl_days),
    )


def decode_token(token: str, expected_type: str) -> dict[str, str | int]:
    settings = get_settings()
    payload = cast(dict[str, Any], jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm]))
    token_type = payload.get("type")
    if token_type != expected_type:
        raise JWTError("Invalid token type")
    return cast(dict[str, str | int], payload)
