from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import cast

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.requests import Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.router import api_router
from app.cache.redis import close_redis
from app.core.config import get_settings
from app.core.errors import (
    http_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from app.core.logging import configure_logging
from app.core.middleware import CSRFMiddleware, RequestIDMiddleware
from app.db.session import close_db


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    yield
    await close_redis()
    await close_db()


async def _http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    return http_exception_handler(request, cast(StarletteHTTPException, exc))


async def _validation_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    return validation_exception_handler(request, cast(RequestValidationError, exc))


async def _unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    return unhandled_exception_handler(request, exc)


def create_app() -> FastAPI:
    settings = get_settings()
    settings.validate_runtime()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(CSRFMiddleware)
    app.add_middleware(RequestIDMiddleware)
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)
    app.add_exception_handler(RequestValidationError, _validation_exception_handler)
    app.add_exception_handler(Exception, _unhandled_exception_handler)
    app.include_router(api_router, prefix=settings.api_v1_prefix)

    return app


app = create_app()
