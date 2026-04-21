from __future__ import annotations

from math import ceil
from typing import TypedDict

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Order, Payment


class PaginatedOrdersResult(TypedDict):
    items: list[Order]
    total: int
    page: int
    page_size: int
    total_pages: int


class PaginatedPaymentsResult(TypedDict):
    items: list[Payment]
    total: int
    page: int
    page_size: int
    total_pages: int


def _apply_pagination(statement: Select, page: int, page_size: int) -> Select:
    offset = (page - 1) * page_size
    return statement.offset(offset).limit(page_size)


def _paginate(total: int, page: int, page_size: int) -> int:
    return ceil(total / page_size) if total else 0


async def list_orders_for_user(
    session: AsyncSession,
    user_id: str,
    page: int,
    page_size: int,
) -> PaginatedOrdersResult:
    count_statement = select(func.count(Order.id)).where(Order.user_id == user_id)
    total = int((await session.execute(count_statement)).scalar_one())

    statement = (
        select(Order)
        .where(Order.user_id == user_id)
        .options(selectinload(Order.items), selectinload(Order.payment))
        .order_by(Order.created_at.desc())
    )
    statement = _apply_pagination(statement, page, page_size)
    rows = await session.execute(statement)
    items = list(rows.scalars().unique().all())

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": _paginate(total, page, page_size),
    }


async def get_order_for_user(session: AsyncSession, user_id: str, order_id: str) -> Order | None:
    statement = (
        select(Order)
        .where(Order.id == order_id, Order.user_id == user_id)
        .options(selectinload(Order.items), selectinload(Order.payment))
    )
    result = await session.execute(statement)
    return result.scalars().unique().first()


async def list_orders_admin(session: AsyncSession, page: int, page_size: int) -> PaginatedOrdersResult:
    total = int((await session.execute(select(func.count(Order.id)))).scalar_one())
    statement = (
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.payment))
        .order_by(Order.created_at.desc())
    )
    statement = _apply_pagination(statement, page, page_size)
    rows = await session.execute(statement)
    items = list(rows.scalars().unique().all())
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": _paginate(total, page, page_size),
    }


async def get_order_admin(session: AsyncSession, order_id: str) -> Order | None:
    statement = select(Order).where(Order.id == order_id).options(selectinload(Order.items), selectinload(Order.payment))
    result = await session.execute(statement)
    return result.scalars().unique().first()


async def get_payment_for_user(session: AsyncSession, user_id: str, reference: str) -> Payment | None:
    statement = (
        select(Payment)
        .join(Payment.order)
        .where(Payment.reference == reference, Order.user_id == user_id)
        .options(selectinload(Payment.order))
    )
    result = await session.execute(statement)
    return result.scalars().unique().first()


async def list_payments_admin(session: AsyncSession, page: int, page_size: int) -> PaginatedPaymentsResult:
    total = int((await session.execute(select(func.count(Payment.id)))).scalar_one())
    statement = select(Payment).options(selectinload(Payment.order)).order_by(Payment.created_at.desc())
    statement = _apply_pagination(statement, page, page_size)
    rows = await session.execute(statement)
    items = list(rows.scalars().unique().all())
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": _paginate(total, page, page_size),
    }
