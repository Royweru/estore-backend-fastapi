from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.cache.redis import get_cached_json, set_cached_json
from app.db.session import get_db_session
from app.api.deps.auth import get_current_user
from app.models import Product, Review, Order, OrderItem, OrderStatus, User
from app.schemas.catalog import (
    CategoryOut,
    ProductListParams,
    ProductListResponse,
    ProductOut,
    ProductSort,
    SizeOut,
    ReviewCreate,
    ReviewOut,
)
from app.services.catalog import (
    ProductListResult,
    get_product_by_id,
    list_categories,
    list_products,
    list_sizes,
)

router = APIRouter()

PRODUCT_LIST_CACHE_TTL_SECONDS = 60
PRODUCT_DETAIL_CACHE_TTL_SECONDS = 300


def _normalize_query(query: str | None) -> str | None:
    if query is None:
        return None
    normalized = query.strip()
    return normalized if normalized else None


def _build_product_list_cache_key(params: ProductListParams) -> str:
    return (
        "catalog:products:"
        f"category={params.category_id or 'all'}:"
        f"size={params.size_id or 'all'}:"
        f"featured={params.featured}:"
        f"q={params.query or ''}:"
        f"page={params.page}:"
        f"page_size={params.page_size}:"
        f"sort={params.sort.value}:"
        f"archived={params.include_archived}"
    )


@router.get("/categories", response_model=list[CategoryOut])
async def get_categories(session: AsyncSession = Depends(get_db_session)) -> list[CategoryOut]:
    rows = await list_categories(session)
    return [CategoryOut.model_validate(row) for row in rows]


@router.get("/sizes", response_model=list[SizeOut])
async def get_sizes(session: AsyncSession = Depends(get_db_session)) -> list[SizeOut]:
    rows = await list_sizes(session)
    return [SizeOut.model_validate(row) for row in rows]


@router.get("/products", response_model=ProductListResponse)
async def get_products(
    category_id: str | None = Query(default=None),
    size_id: str | None = Query(default=None),
    featured: bool | None = Query(default=None),
    query: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    sort: ProductSort = Query(default=ProductSort.newest),
    include_archived: bool = Query(default=False),
    session: AsyncSession = Depends(get_db_session),
) -> ProductListResponse:
    params = ProductListParams(
        category_id=category_id,
        size_id=size_id,
        featured=featured,
        query=_normalize_query(query),
        page=page,
        page_size=page_size,
        sort=sort,
        include_archived=include_archived,
    )
    cache_key = _build_product_list_cache_key(params)
    cached = await get_cached_json(cache_key)
    if cached is not None:
        return ProductListResponse.model_validate(cached)

    payload: ProductListResult = await list_products(session, params)
    response = ProductListResponse(
        items=[ProductOut.model_validate(product) for product in payload["items"]],
        total=int(payload["total"]),
        page=int(payload["page"]),
        page_size=int(payload["page_size"]),
        total_pages=int(payload["total_pages"]),
        sort=payload["sort"],
    )
    await set_cached_json(
        cache_key,
        response.model_dump(mode="json"),
        ttl_seconds=PRODUCT_LIST_CACHE_TTL_SECONDS,
    )
    return response


@router.get("/products/{product_id}", response_model=ProductOut)
async def get_product(product_id: str, session: AsyncSession = Depends(get_db_session)) -> ProductOut:
    cache_key = f"catalog:product:{product_id}"
    cached = await get_cached_json(cache_key)
    if cached is not None:
        return ProductOut.model_validate(cached)

    product = await get_product_by_id(session, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")

    response = ProductOut.model_validate(product)
    await set_cached_json(
        cache_key,
        response.model_dump(mode="json"),
        ttl_seconds=PRODUCT_DETAIL_CACHE_TTL_SECONDS,
    )
    return response


@router.get("/products/{product_id}/reviews", response_model=list[ReviewOut])
async def get_product_reviews(
    product_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    session: AsyncSession = Depends(get_db_session),
) -> list[ReviewOut]:
    offset = (page - 1) * page_size
    statement = (
        select(Review)
        .where(Review.product_id == product_id, Review.is_approved.is_(True))
        .order_by(Review.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    result = await session.execute(statement)
    reviews = result.scalars().all()
    return [ReviewOut.model_validate(r) for r in reviews]


@router.post("/products/{product_id}/reviews", response_model=ReviewOut, status_code=status.HTTP_201_CREATED)
async def create_product_review(
    product_id: str,
    payload: ReviewCreate,
    session: AsyncSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> ReviewOut:
    # 1. Verify the product exists
    product = await get_product_by_id(session, product_id)
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")

    # 2. Verify the user has purchased the item (Verified Purchase)
    purchase_check_stmt = (
        select(OrderItem.id)
        .join(Order, Order.id == OrderItem.order_id)
        .where(
            Order.user_id == user.id,
            Order.status == OrderStatus.paid,
            OrderItem.product_id == product_id,
        )
        .limit(1)
    )
    purchase_result = await session.execute(purchase_check_stmt)
    if purchase_result.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="You can only review products you have purchased."
        )

    # 3. Check if user already reviewed this product
    existing_review_stmt = select(Review.id).where(
        Review.product_id == product_id, 
        Review.user_id == user.id
    ).limit(1)
    existing_result = await session.execute(existing_review_stmt)
    if existing_result.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail="You have already reviewed this product."
        )

    # 4. Create the review
    review = Review(
        product_id=product_id,
        user_id=user.id,
        rating=payload.rating,
        comment=payload.comment,
        is_approved=True,  # Default to true, or False if you want admin moderation
    )
    session.add(review)
    await session.commit()
    await session.refresh(review)

    # Clear product cache so the new rating shows up immediately
    cache_key = f"catalog:product:{product_id}"
    await set_cached_json(cache_key, None, ttl_seconds=1)

    return ReviewOut.model_validate(review)
