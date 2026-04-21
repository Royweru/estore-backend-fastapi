from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import HTTPException, Request, status

from app.cache.redis import get_redis
from app.core.config import get_settings

RateLimiter = Callable[[Request], Awaitable[None]]


def _client_identifier(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def build_rate_limiter(*, prefix: str, max_requests: int, window_seconds: int) -> RateLimiter:
    async def dependency(request: Request) -> None:
        identifier = _client_identifier(request)
        key = f"rate_limit:{prefix}:{identifier}"

        try:
            redis = get_redis()
            count = await redis.incr(key)
            if count == 1:
                await redis.expire(key, window_seconds)
        except Exception:
            return

        if count > max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please try again shortly.",
            )

    return dependency


settings = get_settings()

auth_rate_limit = build_rate_limiter(
    prefix="auth",
    max_requests=settings.auth_rate_limit_max_requests,
    window_seconds=settings.auth_rate_limit_window_seconds,
)

webhook_rate_limit = build_rate_limiter(
    prefix="paystack_webhook",
    max_requests=settings.webhook_rate_limit_max_requests,
    window_seconds=settings.webhook_rate_limit_window_seconds,
)
