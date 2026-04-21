from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import orjson
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import (
    Cart,
    CartItem,
    Order,
    OrderItem,
    OrderStatus,
    Payment,
    PaymentEvent,
    PaymentStatus,
    User,
)
from app.services.cart import calculate_cart_total
from app.services.paystack import initialize_transaction


async def _get_cart_with_items(session: AsyncSession, user_id: str) -> Cart | None:
    statement = (
        select(Cart)
        .where(Cart.user_id == user_id)
        .options(selectinload(Cart.items).selectinload(CartItem.product))
    )
    result = await session.execute(statement)
    return result.scalars().unique().first()


async def initialize_checkout(session: AsyncSession, user: User) -> tuple[Order, Payment]:
    cart = await _get_cart_with_items(session, user.id)
    if cart is None or len(cart.items) == 0:
        raise ValueError("Cart is empty")

    total_amount = calculate_cart_total(cart)
    if total_amount <= Decimal("0"):
        raise ValueError("Cart total is invalid")

    order = Order(
        user_id=user.id,
        status=OrderStatus.pending,
        total_amount=total_amount,
    )
    session.add(order)
    await session.flush()

    for item in cart.items:
        order_item = OrderItem(
            order_id=order.id,
            product_id=item.product_id,
            quantity=item.quantity,
            unit_price=item.product.price,
        )
        session.add(order_item)

    reference = f"estore_{uuid4().hex}"
    paystack_data = await initialize_transaction(user.email, total_amount, reference)

    payment = Payment(
        order_id=order.id,
        provider="paystack",
        reference=paystack_data["reference"],
        authorization_url=paystack_data["authorization_url"],
        access_code=paystack_data["access_code"],
        amount=total_amount,
        status=PaymentStatus.pending,
    )
    session.add(payment)

    for item in list(cart.items):
        await session.delete(item)

    await session.commit()
    await session.refresh(order)
    await session.refresh(payment)
    return order, payment


async def process_paystack_webhook(
    session: AsyncSession,
    event_key: str,
    event_type: str,
    payload: dict[str, object],
) -> bool:
    existing = await session.execute(select(PaymentEvent).where(PaymentEvent.event_key == event_key))
    if existing.scalar_one_or_none() is not None:
        return False

    data = payload.get("data")
    if not isinstance(data, dict):
        raise ValueError("Invalid payload data")
    reference = data.get("reference")
    if not isinstance(reference, str):
        raise ValueError("Missing payment reference")

    payment_result = await session.execute(select(Payment).where(Payment.reference == reference))
    payment = payment_result.scalar_one_or_none()
    if payment is None:
        raise ValueError("Payment not found")

    if event_type == "charge.success":
        if payment.status != PaymentStatus.successful:
            payment.status = PaymentStatus.successful
            payment.paid_at = datetime.now(UTC)
        order_result = await session.execute(select(Order).where(Order.id == payment.order_id))
        order = order_result.scalar_one_or_none()
        if order is not None:
            order.status = OrderStatus.paid
    elif event_type == "charge.failed":
        if payment.status != PaymentStatus.successful:
            payment.status = PaymentStatus.failed

    event = PaymentEvent(
        payment_id=payment.id,
        event_key=event_key,
        event_type=event_type,
        payload=orjson.dumps(payload).decode("utf-8"),
    )
    session.add(event)
    await session.commit()
    return True
