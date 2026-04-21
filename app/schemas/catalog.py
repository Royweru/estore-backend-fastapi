from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_serializer


class ProductSort(str, Enum):
    newest = "newest"
    oldest = "oldest"
    price_asc = "price_asc"
    price_desc = "price_desc"


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    created_at: datetime
    updated_at: datetime


class SizeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    value: str
    created_at: datetime
    updated_at: datetime


class ImageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    product_id: str
    url: str
    created_at: datetime
    updated_at: datetime


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    category_id: str
    size_id: str
    name: str
    description: str
    price: Decimal
    color: str | None = None
    is_featured: bool
    is_archived: bool
    created_at: datetime
    updated_at: datetime
    category: CategoryOut
    size: SizeOut
    images: list[ImageOut]

    @field_serializer("price")
    def serialize_price(self, value: Decimal) -> float:
        return float(value)


class ProductListResponse(BaseModel):
    items: list[ProductOut]
    total: int
    page: int
    page_size: int
    total_pages: int
    sort: ProductSort


class ProductListParams(BaseModel):
    category_id: str | None = None
    size_id: str | None = None
    featured: bool | None = None
    query: str | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    sort: ProductSort = ProductSort.newest
    include_archived: bool = False
