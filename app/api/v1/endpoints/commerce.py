from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps.auth import get_current_user
from app.api.deps.rate_limit import webhook_rate_limit
from app.cache.redis import get_cached_json, set_cached_json
from app.core.config import get_settings
from app.core.metrics import observe_checkout_initialize, observe_payment_webhook
from app.core.middleware import bind_request_context
from app.db.session import get_db_session
from app.models import Cart, User
from app.schemas.commerce import (
    AddCartItemRequest,
    CartOut,
    CheckoutInitializeResponse,
    UpdateCartItemRequest,
)
from app.services.cart import (
    add_cart_item,
    calculate_cart_total,
    clear_cart,
    get_or_create_cart,
    remove_cart_item,
    update_cart_item_quantity,
)
from app.services.checkout import initialize_checkout, process_paystack_webhook
from app.services.paystack import (
    extract_event_timestamp,
    verify_paystack_signature,
    webhook_is_fresh,
)

router = APIRouter()


def _checkout_idempotency_cache_key(user_id: str, idempotency_key: str) -> str:
    return f"checkout:init:{user_id}:{idempotency_key}"


def _cart_response(cart: Cart) -> CartOut:
    payload = CartOut.model_validate(
        {
            **cart.__dict__,
            "items": cart.items,
            "total_amount": calculate_cart_total(cart),
        }
    )
    return payload


@router.get("/cart", response_model=CartOut)
async def get_cart(
    session: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> CartOut:
    cart = await get_or_create_cart(session, user.id)
    return _cart_response(cart)


@router.post("/cart/items", response_model=CartOut)
async def add_item(
    payload: AddCartItemRequest,
    session: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> CartOut:
    try:
        cart = await add_cart_item(session, user.id, payload.product_id, payload.quantity)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return _cart_response(cart)


@router.patch("/cart/items/{item_id}", response_model=CartOut)
async def update_item_quantity(
    item_id: str,
    payload: UpdateCartItemRequest,
    session: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> CartOut:
    try:
        cart = await update_cart_item_quantity(session, user.id, item_id, payload.quantity)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return _cart_response(cart)


@router.delete("/cart/items/{item_id}", response_model=CartOut)
async def delete_item(
    item_id: str,
    session: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> CartOut:
    try:
        cart = await remove_cart_item(session, user.id, item_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return _cart_response(cart)


@router.delete("/cart", response_model=CartOut)
async def delete_cart_items(
    session: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> CartOut:
    cart = await clear_cart(session, user.id)
    return _cart_response(cart)


@router.post("/checkout/initialize", response_model=CheckoutInitializeResponse)
async def checkout_initialize(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> CheckoutInitializeResponse:
    idempotency_key = request.headers.get("Idempotency-Key")
    bind_request_context(
        request,
        user_id=user.id,
        idempotency_key=idempotency_key,
    )

    settings = get_settings()
    cache_key = None
    if idempotency_key:
        cache_key = _checkout_idempotency_cache_key(user.id, idempotency_key)
        cached_payload = await get_cached_json(cache_key)
        if isinstance(cached_payload, dict):
            observe_checkout_initialize("idempotent_hit")
            return CheckoutInitializeResponse.model_validate(cached_payload)

    try:
        order, payment = await initialize_checkout(session, user)
    except ValueError as exc:
        observe_checkout_initialize("validation_error")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except RuntimeError as exc:
        observe_checkout_initialize("provider_unavailable")
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    bind_request_context(
        request,
        order_id=order.id,
        payment_reference=payment.reference,
    )
    payload = CheckoutInitializeResponse(
        order_id=order.id,
        payment_reference=payment.reference,
        authorization_url=payment.authorization_url or "",
        access_code=payment.access_code,
        amount=payment.amount,
        currency=payment.currency,
    )
    if cache_key is not None:
        await set_cached_json(
            cache_key,
            payload.model_dump(mode="json"),
            settings.checkout_idempotency_ttl_seconds,
        )
    observe_checkout_initialize("success")
    return payload


@router.post("/payments/webhooks/paystack")
async def paystack_webhook(
    request: Request,
    _: None = Depends(webhook_rate_limit),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, bool]:
    raw_body = await request.body()
    signature = request.headers.get("x-paystack-signature")

    if not verify_paystack_signature(raw_body, signature):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid webhook signature")

    payload = await request.json()
    if not isinstance(payload, dict):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid webhook payload")

    event_type = payload.get("event")
    if not isinstance(event_type, str):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing event type")

    payment_reference: str | None = None
    data = payload.get("data")
    if isinstance(data, dict):
        reference = data.get("reference")
        if isinstance(reference, str):
            payment_reference = reference
    bind_request_context(request, payment_reference=payment_reference)

    event_id = payload.get("id")
    if not isinstance(event_id, str | int):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing event key")
    event_key = f"paystack:{event_id}"

    event_timestamp = extract_event_timestamp(payload)
    if event_timestamp is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing webhook timestamp")

    settings = get_settings()
    if not webhook_is_fresh(event_timestamp, settings.paystack_webhook_max_age_seconds):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Stale webhook event")

    try:
        processed = await process_paystack_webhook(session, event_key=event_key, event_type=event_type, payload=payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    observe_payment_webhook(event_type, processed)
    return {"processed": processed}
