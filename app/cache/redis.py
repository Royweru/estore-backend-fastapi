from typing import Any, cast

import orjson
from redis.asyncio import Redis

from app.core.config import get_settings

_redis_client: Redis | None = None


def get_redis() -> Redis:
    global _redis_client
    if _redis_client is None:
        settings = get_settings()
        _redis_client = Redis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=False,
        )
    return _redis_client


async def ping_redis() -> bool:
    try:
        client = get_redis()
        pong = await client.ping()
        return bool(pong)
    except Exception:
        return False


async def close_redis() -> None:
    global _redis_client
    if _redis_client is not None:
        await _redis_client.close()
        _redis_client = None


async def get_cached_json(key: str) -> dict[str, Any] | list[Any] | None:
    try:
        client = get_redis()
        value = await client.get(key)
        if value is None:
            return None
        decoded = orjson.loads(value)
        return cast(dict[str, Any] | list[Any], decoded)
    except Exception:
        return None


async def set_cached_json(key: str, payload: Any, ttl_seconds: int) -> None:
    try:
        client = get_redis()
        await client.set(key, orjson.dumps(payload), ex=ttl_seconds)
    except Exception:
        return
