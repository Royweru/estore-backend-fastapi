from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Response

from app.core.config import get_settings
from app.core.metrics import render_metrics

router = APIRouter()


@router.get("/metrics")
async def metrics() -> Response:
    payload, content_type = render_metrics()
    return Response(content=payload, media_type=content_type)


@router.get("/info")
async def info() -> dict[str, str]:
    settings = get_settings()
    return {
        "app": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
        "release": settings.release,
        "commit_sha": settings.commit_sha,
        "instance": settings.instance_name,
        "timestamp_utc": datetime.now(UTC).isoformat(),
    }
