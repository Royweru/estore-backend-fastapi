from time import perf_counter
from uuid import uuid4

import structlog
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response
from structlog.contextvars import bind_contextvars, clear_contextvars

from app.core.metrics import observe_http_request

logger = structlog.get_logger("http.request")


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

        logger.info("request_completed", status_code=response.status_code, duration_ms=duration_ms)
        observe_http_request(request.method, request.url.path, response.status_code, duration_seconds)
        response.headers["X-Request-ID"] = request_id
        clear_contextvars()
        return response
