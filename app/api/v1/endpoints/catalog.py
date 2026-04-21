from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache.redis import get_cached_json, set_cached_json
from app.db.session import get_db_session
from app.schemas.catalog import (
    CategoryOut,
    ProductListParams,
    ProductListResponse,
    ProductOut,
    ProductSort,
    SizeOut,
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
