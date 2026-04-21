from fastapi import APIRouter

from app.api.v1.endpoints.admin_catalog import router as admin_catalog_router
from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.catalog import router as catalog_router
from app.api.v1.endpoints.commerce import router as commerce_router
from app.api.v1.endpoints.health import router as health_router
from app.api.v1.endpoints.meta import router as meta_router
from app.api.v1.endpoints.observability import router as observability_router
from app.api.v1.endpoints.orders import router as orders_router

api_router = APIRouter()
api_router.include_router(health_router, prefix="/health", tags=["health"])
api_router.include_router(meta_router, prefix="/meta", tags=["meta"])
api_router.include_router(auth_router, prefix="/auth", tags=["auth"])
api_router.include_router(admin_catalog_router, prefix="/admin", tags=["admin"])
api_router.include_router(catalog_router, prefix="/catalog", tags=["catalog"])
api_router.include_router(commerce_router, tags=["commerce"])
api_router.include_router(orders_router, tags=["orders"])
api_router.include_router(observability_router, prefix="/observability", tags=["observability"])
