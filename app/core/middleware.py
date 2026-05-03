from time import perf_counter
from uuid import uuid4

import structlog
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response
from structlog.contextvars import bind_contextvars, clear_contextvars

from app.core.config import get_settings
from app.core.metrics import observe_http_request

logger = structlog.get_logger("http.request")


def bind_request_context(request: Request, **values: str | None) -> None:
    context = {key: value for key, value in values.items() if value is not None and value != ""}
    for key, value in context.items():
        setattr(request.state, key, value)
    if context:
        bind_contextvars(**context)


class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        clear_contextvars()
        request_id = request.headers.get("X-Request-ID", str(uuid4()))
        request.state.request_id = request_id
        bind_contextvars(request_id=request_id, method=request.method, path=request.url.path)

        start = perf_counter()
        response = await call_next(request)
        duration_seconds = perf_counter() - start
        duration_ms = round(duration_seconds * 1000, 2)

        log_context: dict[str, str] = {}
        for key in ("user_id", "order_id", "payment_reference", "idempotency_key"):
            value = getattr(request.state, key, None)
            if value:
                log_context[key] = value

        if log_context:
            bind_contextvars(**log_context)
        logger.info("request_completed", status_code=response.status_code, duration_ms=duration_ms, **log_context)
        observe_http_request(request.method, request.url.path, response.status_code, duration_seconds)
        response.headers["X-Request-ID"] = request_id
        clear_contextvars()
        return response


class CSRFMiddleware(BaseHTTPMiddleware):
    _UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

    def __init__(self, app) -> None:  # type: ignore[no-untyped-def]
        super().__init__(app)
        settings = get_settings()
        self.enabled = settings.csrf_enforce
        self.access_cookie_name = settings.access_cookie_name
        self.csrf_cookie_name = settings.csrf_cookie_name
        self.csrf_header_name = settings.csrf_header_name
        self.api_prefix = settings.api_v1_prefix
        self.exempt_paths = set(settings.csrf_exempt_paths)

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        if (
            not self.enabled
            or request.method not in self._UNSAFE_METHODS
            or not request.url.path.startswith(self.api_prefix)
            or request.url.path in self.exempt_paths
        ):
            return await call_next(request)

        if request.cookies.get(self.access_cookie_name) is None:
            return await call_next(request)

        cookie_token = request.cookies.get(self.csrf_cookie_name)
        header_token = request.headers.get(self.csrf_header_name)
        if not cookie_token or not header_token or cookie_token != header_token:
            return JSONResponse(
                status_code=403,
                content={
                    "error": {
                        "code": "FORBIDDEN",
                        "message": "CSRF token invalid or missing",
                    },
                    "request_id": getattr(request.state, "request_id", None),
                },
            )

        return await call_next(request)
