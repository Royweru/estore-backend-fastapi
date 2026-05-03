from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from app.models import OrderStatus, PaymentStatus
from app.services import checkout


class _FakeResult:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value


@pytest.mark.asyncio
async def test_initialize_checkout_does_not_clear_cart(monkeypatch) -> None:
    user = SimpleNamespace(id="user_1", email="user@example.com")
    product = SimpleNamespace(
        id="product_1",
        name="Test Product",
        price=Decimal("100.00"),
        inventory=SimpleNamespace(quantity=5),
    )
    cart_item = SimpleNamespace(
        id="item_1",
        product_id="product_1",
        quantity=2,
        product=product,
    )
    cart = SimpleNamespace(id="cart_1", user_id=user.id, items=[cart_item])

    session = SimpleNamespace(
        add=Mock(),
        flush=AsyncMock(),
        commit=AsyncMock(),
        refresh=AsyncMock(),
        delete=AsyncMock(),
    )

    async def _fake_get_cart(*_, **__):
        return cart

    async def _fake_initialize_transaction(*_, **__):
        return {
            "reference": "pay_ref_1",
            "authorization_url": "https://paystack.example/authorize",
            "access_code": "access_code_1",
        }

    monkeypatch.setattr(checkout, "_get_cart_with_items", _fake_get_cart)
    monkeypatch.setattr(checkout, "_expire_stale_pending_checkouts", AsyncMock(return_value=0))
    monkeypatch.setattr(checkout, "_get_active_pending_checkout", AsyncMock(return_value=None))
    monkeypatch.setattr(checkout, "initialize_transaction", _fake_initialize_transaction)

    order, payment = await checkout.initialize_checkout(session, user)

    assert order.status == OrderStatus.pending
    assert payment.status == PaymentStatus.pending
    assert payment.reference == "pay_ref_1"
    assert len(cart.items) == 1
    session.delete.assert_not_called()
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_initialize_checkout_reuses_recent_pending_checkout(monkeypatch) -> None:
    user = SimpleNamespace(id="user_1", email="user@example.com")
    product = SimpleNamespace(
        id="product_1",
        name="Test Product",
        price=Decimal("100.00"),
        inventory=SimpleNamespace(quantity=5),
    )
    cart_item = SimpleNamespace(
        id="item_1",
        product_id="product_1",
        quantity=2,
        product=product,
    )
    cart = SimpleNamespace(id="cart_1", user_id=user.id, items=[cart_item])

    order = SimpleNamespace(id="order_1")
    payment = SimpleNamespace(
        id="payment_1",
        reference="pay_ref_1",
        created_at=datetime.now(UTC),
    )

    session = SimpleNamespace(
        add=Mock(),
        flush=AsyncMock(),
        commit=AsyncMock(),
        refresh=AsyncMock(),
        delete=AsyncMock(),
    )

    async def _fake_get_cart(*_, **__):
        return cart

    initialize_mock = AsyncMock()
    monkeypatch.setattr(checkout, "_get_cart_with_items", _fake_get_cart)
    monkeypatch.setattr(checkout, "_expire_stale_pending_checkouts", AsyncMock(return_value=0))
    monkeypatch.setattr(checkout, "_get_active_pending_checkout", AsyncMock(return_value=(order, payment)))
    monkeypatch.setattr(checkout, "initialize_transaction", initialize_mock)
    monkeypatch.setattr(checkout, "observe_pending_checkout_age", Mock())

    got_order, got_payment = await checkout.initialize_checkout(session, user)

    assert got_order is order
    assert got_payment is payment
    initialize_mock.assert_not_awaited()
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_reconcile_cart_after_paid_order_decrements_and_deletes() -> None:
    cart_item_full = SimpleNamespace(id="ci_1", product_id="p1", quantity=1)
    cart_item_partial = SimpleNamespace(id="ci_2", product_id="p2", quantity=5)
    cart = SimpleNamespace(user_id="user_1", items=[cart_item_full, cart_item_partial])

    session = SimpleNamespace(
        execute=AsyncMock(return_value=_FakeResult(cart)),
        delete=AsyncMock(),
    )

    order_items = [
        SimpleNamespace(product_id="p1", quantity=1),
        SimpleNamespace(product_id="p2", quantity=2),
    ]

    await checkout._reconcile_cart_after_paid_order(session, "user_1", order_items)

    session.delete.assert_awaited_once_with(cart_item_full)
    assert cart_item_partial.quantity == 3


@pytest.mark.asyncio
async def test_process_paystack_webhook_success_updates_state_and_reconciles(monkeypatch) -> None:
    payment = SimpleNamespace(
        id="payment_1",
        order_id="order_1",
        status=PaymentStatus.pending,
        paid_at=None,
    )
    order_item = SimpleNamespace(product_id="p1", quantity=2)
    order = SimpleNamespace(
        id="order_1",
        user_id="user_1",
        status=OrderStatus.pending,
        items=[order_item],
    )
    inventory = SimpleNamespace(quantity=6)

    session = SimpleNamespace(
        execute=AsyncMock(
            side_effect=[
                _FakeResult(None),
                _FakeResult(payment),
                _FakeResult(order),
                _FakeResult(inventory),
            ]
        ),
        add=Mock(),
        commit=AsyncMock(),
    )

    reconcile_mock = AsyncMock()
    monkeypatch.setattr(checkout, "_reconcile_cart_after_paid_order", reconcile_mock)

    payload = {"data": {"reference": "pay_ref_1"}}
    processed = await checkout.process_paystack_webhook(
        session,
        event_key="paystack:evt_1",
        event_type="charge.success",
        payload=payload,
    )

    assert processed is True
    assert payment.status == PaymentStatus.successful
    assert payment.paid_at is not None
    assert order.status == OrderStatus.paid
    assert inventory.quantity == 4
    reconcile_mock.assert_awaited_once_with(session, "user_1", [order_item])
    session.commit.assert_awaited_once()
    assert session.add.called is True


@pytest.mark.asyncio
async def test_process_paystack_webhook_failed_marks_payment_failed(monkeypatch) -> None:
    payment = SimpleNamespace(
        id="payment_1",
        order_id="order_1",
        status=PaymentStatus.pending,
        paid_at=None,
    )

    session = SimpleNamespace(
        execute=AsyncMock(
            side_effect=[
                _FakeResult(None),
                _FakeResult(payment),
            ]
        ),
        add=Mock(),
        commit=AsyncMock(),
    )

    reconcile_mock = AsyncMock()
    monkeypatch.setattr(checkout, "_reconcile_cart_after_paid_order", reconcile_mock)

    payload = {"data": {"reference": "pay_ref_1"}}
    processed = await checkout.process_paystack_webhook(
        session,
        event_key="paystack:evt_2",
        event_type="charge.failed",
        payload=payload,
    )

    assert processed is True
    assert payment.status == PaymentStatus.failed
    reconcile_mock.assert_not_called()
    session.commit.assert_awaited_once()
    assert session.add.called is True


@pytest.mark.asyncio
async def test_process_paystack_webhook_duplicate_event_is_idempotent() -> None:
    session = SimpleNamespace(
        execute=AsyncMock(return_value=_FakeResult(SimpleNamespace(id="event_1"))),
        add=Mock(),
        commit=AsyncMock(),
    )

    processed = await checkout.process_paystack_webhook(
        session,
        event_key="paystack:evt_3",
        event_type="charge.success",
        payload={"data": {"reference": "pay_ref_1"}},
    )

    assert processed is False
    session.commit.assert_not_called()
    session.add.assert_not_called()
