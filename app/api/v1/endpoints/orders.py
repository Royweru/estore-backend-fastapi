from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps.auth import get_current_admin, get_current_user
from app.db.session import get_db_session
from app.models import User
from app.schemas.commerce import (
    OrderDetailOut,
    OrderListResponse,
    OrderOut,
    PaymentListResponse,
    PaymentOut,
)
from app.services.orders import (
    get_order_admin,
    get_order_for_user,
    get_payment_for_user,
    list_orders_admin,
    list_orders_for_user,
    list_payments_admin,
)

router = APIRouter()


@router.get("/orders", response_model=OrderListResponse)
async def list_my_orders(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    session: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> OrderListResponse:
    result = await list_orders_for_user(session, user.id, page=page, page_size=page_size)
    return OrderListResponse(
        items=[OrderOut.model_validate(item) for item in result["items"]],
        total=result["total"],
        page=result["page"],
        page_size=result["page_size"],
        total_pages=result["total_pages"],
    )


@router.get("/orders/{order_id}", response_model=OrderDetailOut)
async def get_my_order(
    order_id: str,
    session: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> OrderDetailOut:
    order = await get_order_for_user(session, user.id, order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    return OrderDetailOut.model_validate(order)


@router.get("/payments/{reference}", response_model=PaymentOut)
async def get_my_payment(
    reference: str,
    session: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> PaymentOut:
    payment = await get_payment_for_user(session, user.id, reference)
    if payment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
    return PaymentOut.model_validate(payment)


@router.get("/admin/orders", response_model=OrderListResponse)
async def list_orders_as_admin(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    session: AsyncSession = Depends(get_db_session),
    _: User = Depends(get_current_admin),
) -> OrderListResponse:
    result = await list_orders_admin(session, page=page, page_size=page_size)
    return OrderListResponse(
        items=[OrderOut.model_validate(item) for item in result["items"]],
        total=result["total"],
        page=result["page"],
        page_size=result["page_size"],
        total_pages=result["total_pages"],
    )


@router.get("/admin/orders/{order_id}", response_model=OrderDetailOut)
async def get_order_as_admin(
    order_id: str,
    session: AsyncSession = Depends(get_db_session),
    _: User = Depends(get_current_admin),
) -> OrderDetailOut:
    order = await get_order_admin(session, order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    return OrderDetailOut.model_validate(order)


@router.get("/admin/payments", response_model=PaymentListResponse)
async def list_payments_as_admin(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    session: AsyncSession = Depends(get_db_session),
    _: User = Depends(get_current_admin),
) -> PaymentListResponse:
    result = await list_payments_admin(session, page=page, page_size=page_size)
    return PaymentListResponse(
        items=[PaymentOut.model_validate(item) for item in result["items"]],
        total=result["total"],
        page=result["page"],
        page_size=result["page_size"],
        total_pages=result["total_pages"],
    )
