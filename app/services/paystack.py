from __future__ import annotations

import hashlib
import hmac
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, TypedDict, cast

import httpx

from app.core.config import get_settings


class PaystackInitializeResult(TypedDict):
    authorization_url: str
    access_code: str
    reference: str


def extract_event_timestamp(payload: dict[str, object]) -> datetime | None:
    data = payload.get("data")
    if not isinstance(data, dict):
        return None

    for field in ("paid_at", "created_at", "createdAt", "paidAt"):
        value = data.get(field)
        if isinstance(value, int):
            return datetime.fromtimestamp(value, tz=UTC)
        if isinstance(value, str) and value:
            parsed = value.replace("Z", "+00:00")
            try:
                dt = datetime.fromisoformat(parsed)
                if dt.tzinfo is None:
                    return dt.replace(tzinfo=UTC)
                return dt.astimezone(UTC)
            except ValueError:
                continue

    return None


def webhook_is_fresh(event_timestamp: datetime, max_age_seconds: int) -> bool:
    age = datetime.now(UTC) - event_timestamp
    return age.total_seconds() <= max_age_seconds


def verify_paystack_signature(payload: bytes, signature: str | None) -> bool:
    if not signature:
        return False
    secret = get_settings().paystack_webhook_secret
    if not secret:
        return False

    expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha512).hexdigest()
    return hmac.compare_digest(expected, signature)


async def initialize_transaction(email: str, amount: Decimal, reference: str) -> PaystackInitializeResult:
    settings = get_settings()
    if not settings.paystack_secret_key:
        raise RuntimeError("Paystack secret key not configured")

    amount_kobo = int((amount * 100).to_integral_value())
    payload = {
        "email": email,
        "amount": amount_kobo,
        "reference": reference,
        "currency": settings.paystack_currency,
    }
    if settings.paystack_callback_url:
        payload["callback_url"] = settings.paystack_callback_url

    headers = {
        "Authorization": f"Bearer {settings.paystack_secret_key}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.post(
            f"{settings.paystack_base_url}/transaction/initialize",
            json=payload,
            headers=headers,
        )
    response.raise_for_status()

    body = cast(dict[str, Any], response.json())
    data = cast(dict[str, Any], body.get("data", {}))
    return {
        "authorization_url": str(data["authorization_url"]),
        "access_code": str(data["access_code"]),
        "reference": str(data["reference"]),
    }
