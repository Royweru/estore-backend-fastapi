from fastapi import APIRouter

from app.core.config import get_settings

router = APIRouter()


@router.get("")
async def meta() -> dict[str, str]:
    settings = get_settings()
    return {
        "app": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
    }
