from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.api.deps.auth import get_current_user
from app.db.session import get_db_session
from app.main import app
from app.models import OrderStatus, PaymentStatus, UserRole


def _user() -> SimpleNamespace:
    now = datetime.now(UTC)
    return SimpleNamespace(
        id="user_1",
        email="user@example.com",
        full_name="User",
        role=UserRole.customer,
        is_active=True,
        created_at=now,
        updated_at=now,
    )


async def _fake_db_session():
    yield None


def test_guest_cart_to_auth_checkout_webhook_and_order_visibility(monkeypatch) -> None:
    from app.api.v1.endpoints import auth, commerce, orders

    user = _user()
    order = SimpleNamespace(
        id="order_1",
        user_id=user.id,
        status=OrderStatus.pending,
        total_amount=Decimal("2500.00"),
        currency="KES",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
        items=[],
        payment=None,
    )
    payment = SimpleNamespace(
        id="payment_1",
        order_id=order.id,
        reference="ref_1",
        amount=Decimal("2500.00"),
        currency="KES",
        access_code="code_1",
        status=PaymentStatus.pending,
        authorization_url="https://paystack.example/authorize",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    order.payment = payment
    payment.order = order

    async def _fake_authenticate_user(*_, **__):
        return user

    async def _fake_refresh_token_record(*_, **__):
        return None

    monkeypatch.setattr(auth, "authenticate_user", _fake_authenticate_user)
    monkeypatch.setattr(auth, "create_refresh_token_record", _fake_refresh_token_record)
    monkeypatch.setattr(auth, "generate_token_id", lambda: "refresh_jti")
    monkeypatch.setattr(auth, "create_access_token", lambda *_: "access.token")
    monkeypatch.setattr(auth, "create_refresh_token", lambda *_: "refresh.token")

    async def _fake_current_user():
        return user

    async def _fake_initialize_checkout(*_, **__):
        return order, payment

    async def _fake_process_webhook(*_, **__):
        order.status = OrderStatus.paid
        payment.status = PaymentStatus.successful
        payment.paid_at = datetime.now(UTC)
        return True

    async def _fake_get_order_for_user(*_, **__):
        return order

    async def _fake_get_payment_for_user(*_, **__):
        return payment

    monkeypatch.setattr(commerce, "initialize_checkout", _fake_initialize_checkout)
    monkeypatch.setattr(commerce, "verify_paystack_signature", lambda *_: True)
    monkeypatch.setattr(commerce, "process_paystack_webhook", _fake_process_webhook)
    monkeypatch.setattr(orders, "get_order_for_user", _fake_get_order_for_user)
    monkeypatch.setattr(orders, "get_payment_for_user", _fake_get_payment_for_user)

    app.dependency_overrides[get_current_user] = _fake_current_user
    app.dependency_overrides[get_db_session] = _fake_db_session

    try:
        client = TestClient(app)
        login_response = client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": "password123"},
        )
        assert login_response.status_code == 200
        assert login_response.json()["user"]["id"] == user.id

        checkout_response = client.post("/api/v1/checkout/initialize")
        assert checkout_response.status_code == 200
        assert checkout_response.json()["payment_reference"] == payment.reference

        webhook_response = client.post(
            "/api/v1/payments/webhooks/paystack",
            json={
                "id": "evt_1",
                "event": "charge.success",
                "data": {
                    "reference": payment.reference,
                    "paid_at": datetime.now(UTC).isoformat(),
                },
            },
            headers={"x-paystack-signature": "sig"},
        )
        assert webhook_response.status_code == 200
        assert webhook_response.json() == {"processed": True}

        order_response = client.get(f"/api/v1/orders/{order.id}")
        assert order_response.status_code == 200
        assert order_response.json()["status"] == OrderStatus.paid.value

        payment_response = client.get(f"/api/v1/payments/{payment.reference}")
        assert payment_response.status_code == 200
        assert payment_response.json()["status"] == PaymentStatus.successful.value
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_stale_pending_checkout_is_cancelled(monkeypatch) -> None:
    from app.services import checkout

    stale_payment = SimpleNamespace(
        status=PaymentStatus.pending,
        created_at=datetime.now(UTC) - timedelta(minutes=90),
    )
    stale_order = SimpleNamespace(
        status=OrderStatus.pending,
        payment=stale_payment,
    )

    class _FakeResult:
        def __init__(self, items):
            self._items = items

        def scalars(self):
            return self

        def unique(self):
            return self

        def all(self):
            return self._items

    session = SimpleNamespace(
        execute=AsyncMock(return_value=_FakeResult([stale_order])),
    )

    result = await checkout._expire_stale_pending_checkouts(session, "user_1")

    assert result == 1
    assert stale_order.status == OrderStatus.cancelled
    assert stale_payment.status == PaymentStatus.failed
