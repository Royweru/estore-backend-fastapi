from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import orjson
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.metrics import observe_pending_checkout_age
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
    Product,
    Inventory,
)
from app.services.cart import calculate_cart_total
from app.services.paystack import initialize_transaction


async def _get_cart_with_items(session: AsyncSession, user_id: str, *, for_update: bool = False) -> Cart | None:
    statement = (
        select(Cart)
        .where(Cart.user_id == user_id)
        .options(
            selectinload(Cart.items)
            .selectinload(CartItem.product)
            .selectinload(Product.inventory)
        )
    )
    if for_update:
        statement = statement.with_for_update()
    result = await session.execute(statement)
    return result.scalars().unique().first()


def _pending_cutoff() -> datetime:
    settings = get_settings()
    return datetime.now(UTC) - timedelta(minutes=settings.checkout_pending_expiry_minutes)


async def _expire_stale_pending_checkouts(session: AsyncSession, user_id: str) -> int:
    cutoff = _pending_cutoff()
    statement = (
        select(Order)
        .join(Order.payment)
        .where(
            Order.user_id == user_id,
            Order.status == OrderStatus.pending,
            Payment.status == PaymentStatus.pending,
            Payment.created_at < cutoff,
        )
        .options(selectinload(Order.payment))
        .with_for_update()
    )
    result = await session.execute(statement)
    stale_orders = list(result.scalars().unique().all())

    for order in stale_orders:
        order.status = OrderStatus.cancelled
        if order.payment is not None and order.payment.status == PaymentStatus.pending:
            order.payment.status = PaymentStatus.failed

    return len(stale_orders)


async def _get_active_pending_checkout(session: AsyncSession, user_id: str) -> tuple[Order, Payment] | None:
    cutoff = _pending_cutoff()
    statement = (
        select(Order)
        .join(Order.payment)
        .where(
            Order.user_id == user_id,
            Order.status == OrderStatus.pending,
            Payment.status == PaymentStatus.pending,
            Payment.created_at >= cutoff,
        )
        .options(selectinload(Order.payment))
        .order_by(Order.created_at.desc())
        .limit(1)
        .with_for_update()
    )
    result = await session.execute(statement)
    active_order = result.scalars().unique().first()
    if active_order is None or active_order.payment is None:
        return None
    return active_order, active_order.payment


async def _reconcile_cart_after_paid_order(
    session: AsyncSession,
    user_id: str,
    order_items: list[OrderItem],
) -> None:
    """Remove only purchased quantities from the active cart after payment success."""
    cart_result = await session.execute(
        select(Cart).where(Cart.user_id == user_id).options(selectinload(Cart.items))
    )
    cart = cart_result.scalar_one_or_none()
    if cart is None:
        return

    by_product: dict[str, CartItem] = {item.product_id: item for item in cart.items}
    for ordered in order_items:
        cart_item = by_product.get(ordered.product_id)
        if cart_item is None:
            continue
        if cart_item.quantity <= ordered.quantity:
            await session.delete(cart_item)
            continue
        cart_item.quantity -= ordered.quantity


async def initialize_checkout(session: AsyncSession, user: User) -> tuple[Order, Payment]:
    cart = await _get_cart_with_items(session, user.id, for_update=True)
    if cart is None or len(cart.items) == 0:
        raise ValueError("Cart is empty")

    await _expire_stale_pending_checkouts(session, user.id)
    active_pending = await _get_active_pending_checkout(session, user.id)
    if active_pending is not None:
        order, payment = active_pending
        if payment.created_at is not None:
            pending_age_seconds = (datetime.now(UTC) - payment.created_at).total_seconds()
            observe_pending_checkout_age(pending_age_seconds)
        await session.commit()
        return order, payment

    total_amount = calculate_cart_total(cart)
    if total_amount <= Decimal("0"):
        raise ValueError("Cart total is invalid")

    # Inventory check
    for item in cart.items:
        product_inventory = item.product.inventory
        if not product_inventory or product_inventory.quantity < item.quantity:
            raise ValueError(f"Not enough stock for product: {item.product.name}. Available: {product_inventory.quantity if product_inventory else 0}")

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

    await session.commit()
    await session.refresh(order)
    await session.refresh(payment)
    observe_pending_checkout_age(0.0)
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

    payment_result = await session.execute(select(Payment).where(Payment.reference == reference).with_for_update())
    payment = payment_result.scalar_one_or_none()
    if payment is None:
        raise ValueError("Payment not found")

    if event_type == "charge.success":
        if payment.status != PaymentStatus.successful:
            payment.status = PaymentStatus.successful
            payment.paid_at = datetime.now(UTC)

        order_result = await session.execute(
            select(Order).where(Order.id == payment.order_id).options(selectinload(Order.items)).with_for_update()
        )
        order = order_result.scalar_one_or_none()

        if order is not None and order.status != OrderStatus.paid:
            order.status = OrderStatus.paid

            # Decrement inventory upon successful payment
            for item in order.items:
                inv_result = await session.execute(
                    select(Inventory).where(Inventory.product_id == item.product_id).with_for_update()
                )
                inventory = inv_result.scalar_one_or_none()
                if inventory:
                    inventory.quantity = max(0, inventory.quantity - item.quantity)
            await _reconcile_cart_after_paid_order(session, order.user_id, order.items)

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
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        duplicate = await session.execute(select(PaymentEvent).where(PaymentEvent.event_key == event_key))
        if duplicate.scalar_one_or_none() is not None:
            return False
        raise
    return True
