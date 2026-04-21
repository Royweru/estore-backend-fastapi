from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Cart, CartItem, Product


async def get_or_create_cart(session: AsyncSession, user_id: str) -> Cart:
    statement = (
        select(Cart)
        .where(Cart.user_id == user_id)
        .options(selectinload(Cart.items).selectinload(CartItem.product).selectinload(Product.category))
        .options(selectinload(Cart.items).selectinload(CartItem.product).selectinload(Product.size))
        .options(selectinload(Cart.items).selectinload(CartItem.product).selectinload(Product.images))
    )
    result = await session.execute(statement)
    cart = result.scalars().unique().first()
    if cart is not None:
        return cart

    cart = Cart(user_id=user_id)
    session.add(cart)
    await session.commit()
    await session.refresh(cart)
    return await get_or_create_cart(session, user_id)


def calculate_cart_total(cart: Cart) -> Decimal:
    total = Decimal("0")
    for item in cart.items:
        total += item.product.price * item.quantity
    return total


async def add_cart_item(session: AsyncSession, user_id: str, product_id: str, quantity: int) -> Cart:
    cart = await get_or_create_cart(session, user_id)

    product = await session.get(Product, product_id)
    if product is None or product.is_archived:
        raise ValueError("Product is not available")

    existing = next((item for item in cart.items if item.product_id == product_id), None)
    if existing is not None:
        existing.quantity += quantity
    else:
        session.add(CartItem(cart_id=cart.id, product_id=product_id, quantity=quantity))

    await session.commit()
    return await get_or_create_cart(session, user_id)


async def update_cart_item_quantity(session: AsyncSession, user_id: str, item_id: str, quantity: int) -> Cart:
    cart = await get_or_create_cart(session, user_id)
    item = next((entry for entry in cart.items if entry.id == item_id), None)
    if item is None:
        raise ValueError("Cart item not found")

    item.quantity = quantity
    await session.commit()
    return await get_or_create_cart(session, user_id)


async def remove_cart_item(session: AsyncSession, user_id: str, item_id: str) -> Cart:
    cart = await get_or_create_cart(session, user_id)
    item = next((entry for entry in cart.items if entry.id == item_id), None)
    if item is None:
        raise ValueError("Cart item not found")

    await session.delete(item)
    await session.commit()
    return await get_or_create_cart(session, user_id)


async def clear_cart(session: AsyncSession, user_id: str) -> Cart:
    cart = await get_or_create_cart(session, user_id)
    for item in list(cart.items):
        await session.delete(item)
    await session.commit()
    return await get_or_create_cart(session, user_id)
