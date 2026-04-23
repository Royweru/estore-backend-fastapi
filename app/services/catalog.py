from __future__ import annotations

from math import ceil
from typing import TypedDict

from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.sql.elements import ColumnElement

from app.models import Category, Product, Size, Inventory
from app.schemas.catalog import ProductListParams, ProductSort


class ProductListResult(TypedDict):
    items: list[Product]
    total: int
    page: int
    page_size: int
    total_pages: int
    sort: ProductSort


async def list_categories(session: AsyncSession) -> list[Category]:
    statement = select(Category).order_by(Category.name.asc())
    result = await session.execute(statement)
    return list(result.scalars().all())


async def list_sizes(session: AsyncSession) -> list[Size]:
    statement = select(Size).order_by(Size.name.asc())
    result = await session.execute(statement)
    return list(result.scalars().all())


def _build_product_filters(params: ProductListParams) -> list[ColumnElement[bool]]:
    filters: list[ColumnElement[bool]] = []

    if not params.include_archived:
        filters.append(Product.is_archived.is_(False))
    if params.category_id:
        filters.append(Product.category_id == params.category_id)
    if params.size_id:
        filters.append(Product.size_id == params.size_id)
    if params.featured is not None:
        filters.append(Product.is_featured.is_(params.featured))
    if params.query:
        query = f"%{params.query.strip()}%"
        filters.append(
            or_(
                Product.name.ilike(query),
                Product.description.ilike(query),
            )
        )

    # Join Inventory to filter where quantity > 0
    # We will do this by applying a filter if we want to only return in-stock items.
    # For now, let's keep it simple.

    return filters


def _apply_sort(statement: Select[tuple[Product]], sort: ProductSort) -> Select[tuple[Product]]:
    if sort == ProductSort.oldest:
        return statement.order_by(Product.created_at.asc())
    if sort == ProductSort.price_asc:
        return statement.order_by(Product.price.asc(), Product.created_at.desc())
    if sort == ProductSort.price_desc:
        return statement.order_by(Product.price.desc(), Product.created_at.desc())
    return statement.order_by(Product.created_at.desc())


def _attach_average_rating(product: Product) -> None:
    if getattr(product, "reviews", None):
        total_rating = sum(r.rating for r in product.reviews)
        product.average_rating = total_rating / len(product.reviews)
    else:
        product.average_rating = None

async def list_products(session: AsyncSession, params: ProductListParams) -> ProductListResult:
    filters = _build_product_filters(params)

    count_statement = select(func.count(Product.id))
    if filters:
        count_statement = count_statement.where(*filters)

    total = int((await session.execute(count_statement)).scalar_one())

    offset = (params.page - 1) * params.page_size
    statement = (
        select(Product)
        .options(
            selectinload(Product.category),
            selectinload(Product.size),
            selectinload(Product.images),
            selectinload(Product.inventory),
            selectinload(Product.reviews),
        )
        .offset(offset)
        .limit(params.page_size)
    )

    if filters:
        statement = statement.where(*filters)
    statement = _apply_sort(statement, params.sort)

    rows = await session.execute(statement)
    products = list(rows.scalars().unique().all())
    for p in products:
        _attach_average_rating(p)
        
    total_pages = ceil(total / params.page_size) if total else 0

    return {
        "items": products,
        "total": total,
        "page": params.page,
        "page_size": params.page_size,
        "total_pages": total_pages,
        "sort": params.sort,
    }


async def get_product_by_id(session: AsyncSession, product_id: str) -> Product | None:
    statement = (
        select(Product)
        .where(Product.id == product_id)
        .options(
            selectinload(Product.category),
            selectinload(Product.size),
            selectinload(Product.images),
            selectinload(Product.inventory),
            selectinload(Product.reviews),
        )
    )

    result = await session.execute(statement)
    product = result.scalars().unique().first()
    if product:
        _attach_average_rating(product)
    return product
