from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from app.api.deps.auth import get_current_user
from app.db.session import get_db_session
from app.main import app
from app.models import UserRole


def _fake_user() -> SimpleNamespace:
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


def test_checkout_requires_auth() -> None:
    client = TestClient(app)
    response = client.post("/api/v1/checkout/initialize")
    assert response.status_code == 401


def test_checkout_initialize_success(monkeypatch) -> None:
    from app.api.v1.endpoints import commerce

    user = _fake_user()

    async def _fake_current_user():
        return user

    async def _fake_initialize_checkout(*_, **__):
        order = SimpleNamespace(id="order_1")
        payment = SimpleNamespace(
            reference="ref_1",
            authorization_url="https://paystack.example/authorize",
            access_code="code_1",
            amount=Decimal("2500.00"),
            currency="KES",
        )
        return order, payment

    app.dependency_overrides[get_current_user] = _fake_current_user
    app.dependency_overrides[get_db_session] = _fake_db_session
    monkeypatch.setattr(commerce, "initialize_checkout", _fake_initialize_checkout)

    client = TestClient(app)
    response = client.post("/api/v1/checkout/initialize")

    assert response.status_code == 200
    payload = response.json()
    assert payload["order_id"] == "order_1"
    assert payload["payment_reference"] == "ref_1"

    app.dependency_overrides.clear()


def test_checkout_initialize_idempotency_cache_hit(monkeypatch) -> None:
    from app.api.v1.endpoints import commerce

    user = _fake_user()

    async def _fake_current_user():
        return user

    initialize_mock = AsyncMock()
    monkeypatch.setattr(commerce, "initialize_checkout", initialize_mock)
    monkeypatch.setattr(
        commerce,
        "get_cached_json",
        AsyncMock(
            return_value={
                "order_id": "order_cached",
                "payment_reference": "ref_cached",
                "authorization_url": "https://paystack.example/authorize",
                "access_code": "code_cached",
                "amount": 2500.0,
                "currency": "KES",
            }
        ),
    )

    app.dependency_overrides[get_current_user] = _fake_current_user
    app.dependency_overrides[get_db_session] = _fake_db_session

    try:
        client = TestClient(app)
        response = client.post(
            "/api/v1/checkout/initialize",
            headers={"Idempotency-Key": "checkout-key-1"},
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["order_id"] == "order_cached"
        assert payload["payment_reference"] == "ref_cached"
        initialize_mock.assert_not_awaited()
    finally:
        app.dependency_overrides.clear()


def test_paystack_webhook_invalid_signature() -> None:
    client = TestClient(app)
    response = client.post(
        "/api/v1/payments/webhooks/paystack",
        json={"id": "evt_1", "event": "charge.success", "data": {"reference": "ref"}},
    )
    assert response.status_code == 401


def test_paystack_webhook_processed_response(monkeypatch) -> None:
    from app.api.v1.endpoints import commerce

    async def _fake_process(*_, **__):
        return False

    monkeypatch.setattr(commerce, "verify_paystack_signature", lambda *_: True)
    monkeypatch.setattr(commerce, "process_paystack_webhook", _fake_process)
    app.dependency_overrides[get_db_session] = _fake_db_session
    now = (datetime.now(UTC) - timedelta(seconds=10)).isoformat()

    try:
        client = TestClient(app)
        response = client.post(
            "/api/v1/payments/webhooks/paystack",
            json={"id": "evt_1", "event": "charge.success", "data": {"reference": "ref_1", "paid_at": now}},
            headers={"x-paystack-signature": "sig"},
        )

        assert response.status_code == 200
        assert response.json() == {"processed": False}
    finally:
        app.dependency_overrides.clear()
