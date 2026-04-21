from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps.auth import get_current_admin
from app.db.session import get_db_session
from app.models import Category, Image, Product, Size, User

router = APIRouter()


def _parse_range(range_param: str | None) -> tuple[int, int]:
    if not range_param:
        return 0, 49
    try:
        raw = json.loads(range_param)
        if isinstance(raw, list) and len(raw) == 2:
            start = max(int(raw[0]), 0)
            end = max(int(raw[1]), start)
            return start, end
    except Exception:
        return 0, 49
    return 0, 49


def _json_decimal(value: Decimal) -> float:
    return float(value)


def _category_out(category: Category) -> dict[str, Any]:
    return {
        "id": category.id,
        "name": category.name,
    }


def _size_out(size: Size) -> dict[str, Any]:
    return {
        "id": size.id,
        "name": size.name,
        "value": size.value,
    }


def _product_out(product: Product) -> dict[str, Any]:
    return {
        "id": product.id,
        "name": product.name,
        "description": product.description,
        "categoryId": product.category_id,
        "sizeId": product.size_id,
        "price": _json_decimal(product.price),
        "color": product.color,
        "isFeatured": product.is_featured,
        "isArchived": product.is_archived,
        "images": [{"id": image.id, "url": image.url} for image in product.images],
    }


async def _set_total_headers(response: Response, total: int) -> None:
    response.headers["X-Total-Count"] = str(total)
    response.headers["Access-Control-Expose-Headers"] = "X-Total-Count"


@router.get("/categories")
async def list_categories(
    response: Response,
    range: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db_session),
    _: User = Depends(get_current_admin),
) -> list[dict[str, Any]]:
    total = int((await session.execute(select(func.count(Category.id)))).scalar_one())
    start, end = _parse_range(range)
    limit = (end - start) + 1

    rows = await session.execute(select(Category).order_by(Category.name.asc()).offset(start).limit(limit))
    await _set_total_headers(response, total)
    return [_category_out(item) for item in rows.scalars().all()]


@router.get("/categories/{category_id}")
async def get_category(
    category_id: str,
    session: AsyncSession = Depends(get_db_session),
    _: User = Depends(get_current_admin),
) -> dict[str, Any]:
    category = await session.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")
    return _category_out(category)


@router.post("/categories", status_code=status.HTTP_201_CREATED)
async def create_category(
    payload: dict[str, Any],
    session: AsyncSession = Depends(get_db_session),
    _: User = Depends(get_current_admin),
) -> dict[str, Any]:
    name = str(payload.get("name", "")).strip()
    if not name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Category name is required")

    category = Category(name=name)
    session.add(category)
    await session.commit()
    await session.refresh(category)
    return _category_out(category)


@router.put("/categories/{category_id}")
async def update_category(
    category_id: str,
    payload: dict[str, Any],
    session: AsyncSession = Depends(get_db_session),
    _: User = Depends(get_current_admin),
) -> dict[str, Any]:
    category = await session.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")

    name = str(payload.get("name", "")).strip()
    if not name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Category name is required")

    category.name = name
    await session.commit()
    await session.refresh(category)
    return _category_out(category)


@router.delete("/categories/{category_id}")
async def delete_category(
    category_id: str,
    session: AsyncSession = Depends(get_db_session),
    _: User = Depends(get_current_admin),
) -> dict[str, Any]:
    category = await session.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")
    await session.delete(category)
    await session.commit()
    return _category_out(category)


@router.get("/sizes")
async def list_sizes(
    response: Response,
    range: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db_session),
    _: User = Depends(get_current_admin),
) -> list[dict[str, Any]]:
    total = int((await session.execute(select(func.count(Size.id)))).scalar_one())
    start, end = _parse_range(range)
    limit = (end - start) + 1

    rows = await session.execute(select(Size).order_by(Size.name.asc()).offset(start).limit(limit))
    await _set_total_headers(response, total)
    return [_size_out(item) for item in rows.scalars().all()]


@router.get("/sizes/{size_id}")
async def get_size(
    size_id: str,
    session: AsyncSession = Depends(get_db_session),
    _: User = Depends(get_current_admin),
) -> dict[str, Any]:
    size = await session.get(Size, size_id)
    if size is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Size not found")
    return _size_out(size)


@router.post("/sizes", status_code=status.HTTP_201_CREATED)
async def create_size(
    payload: dict[str, Any],
    session: AsyncSession = Depends(get_db_session),
    _: User = Depends(get_current_admin),
) -> dict[str, Any]:
    name = str(payload.get("name", "")).strip()
    value = str(payload.get("value", "")).strip()
    if not name or not value:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Size name and value are required")

    size = Size(name=name, value=value)
    session.add(size)
    await session.commit()
    await session.refresh(size)
    return _size_out(size)


@router.put("/sizes/{size_id}")
async def update_size(
    size_id: str,
    payload: dict[str, Any],
    session: AsyncSession = Depends(get_db_session),
    _: User = Depends(get_current_admin),
) -> dict[str, Any]:
    size = await session.get(Size, size_id)
    if size is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Size not found")

    name = str(payload.get("name", "")).strip()
    value = str(payload.get("value", "")).strip()
    if not name or not value:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Size name and value are required")

    size.name = name
    size.value = value
    await session.commit()
    await session.refresh(size)
    return _size_out(size)


@router.delete("/sizes/{size_id}")
async def delete_size(
    size_id: str,
    session: AsyncSession = Depends(get_db_session),
    _: User = Depends(get_current_admin),
) -> dict[str, Any]:
    size = await session.get(Size, size_id)
    if size is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Size not found")
    await session.delete(size)
    await session.commit()
    return _size_out(size)


@router.get("/products")
async def list_products(
    response: Response,
    range: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db_session),
    _: User = Depends(get_current_admin),
) -> list[dict[str, Any]]:
    total = int((await session.execute(select(func.count(Product.id)))).scalar_one())
    start, end = _parse_range(range)
    limit = (end - start) + 1

    rows = await session.execute(
        select(Product)
        .options(selectinload(Product.images))
        .order_by(Product.created_at.desc())
        .offset(start)
        .limit(limit)
    )

    await _set_total_headers(response, total)
    return [_product_out(item) for item in rows.scalars().unique().all()]


@router.get("/products/{product_id}")
async def get_product(
    product_id: str,
    session: AsyncSession = Depends(get_db_session),
    _: User = Depends(get_current_admin),
) -> dict[str, Any]:
    result = await session.execute(
        select(Product).where(Product.id == product_id).options(selectinload(Product.images))
    )
    product = result.scalars().unique().first()
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    return _product_out(product)


@router.post("/products", status_code=status.HTTP_201_CREATED)
async def create_product(
    payload: dict[str, Any],
    session: AsyncSession = Depends(get_db_session),
    _: User = Depends(get_current_admin),
) -> dict[str, Any]:
    category_id = str(payload.get("categoryId", "")).strip()
    size_id = str(payload.get("sizeId", "")).strip()
    name = str(payload.get("name", "")).strip()
    description = str(payload.get("description", "")).strip()
    price = payload.get("price")

    if not category_id or not size_id or not name or not description or price is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing required product fields")

    product = Product(
        category_id=category_id,
        size_id=size_id,
        name=name,
        description=description,
        price=Decimal(str(price)),
        color=str(payload.get("color", "")),
        is_featured=bool(payload.get("isFeatured", False)),
        is_archived=bool(payload.get("isArchived", False)),
    )
    session.add(product)
    await session.flush()

    images = payload.get("images", [])
    if isinstance(images, list):
        for image in images:
            if isinstance(image, dict) and isinstance(image.get("url"), str):
                session.add(Image(product_id=product.id, url=image["url"]))

    await session.commit()
    await session.refresh(product)
    await session.refresh(product, attribute_names=["images"])
    return _product_out(product)


@router.put("/products/{product_id}")
async def update_product(
    product_id: str,
    payload: dict[str, Any],
    session: AsyncSession = Depends(get_db_session),
    _: User = Depends(get_current_admin),
) -> dict[str, Any]:
    result = await session.execute(
        select(Product).where(Product.id == product_id).options(selectinload(Product.images))
    )
    product = result.scalars().unique().first()
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")

    product.category_id = str(payload.get("categoryId", product.category_id))
    product.size_id = str(payload.get("sizeId", product.size_id))
    product.name = str(payload.get("name", product.name))
    product.description = str(payload.get("description", product.description))
    product.price = Decimal(str(payload.get("price", product.price)))
    product.color = str(payload.get("color", product.color or ""))
    product.is_featured = bool(payload.get("isFeatured", product.is_featured))
    product.is_archived = bool(payload.get("isArchived", product.is_archived))

    for image in list(product.images):
        await session.delete(image)

    images = payload.get("images", [])
    if isinstance(images, list):
        for image in images:
            if isinstance(image, dict) and isinstance(image.get("url"), str):
                session.add(Image(product_id=product.id, url=image["url"]))

    await session.commit()
    refreshed = await session.execute(
        select(Product).where(Product.id == product_id).options(selectinload(Product.images))
    )
    updated = refreshed.scalars().unique().first()
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    return _product_out(updated)


@router.delete("/products/{product_id}")
async def delete_product(
    product_id: str,
    session: AsyncSession = Depends(get_db_session),
    _: User = Depends(get_current_admin),
) -> dict[str, Any]:
    product = await session.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    await session.delete(product)
    await session.commit()
    return {"id": product_id}
