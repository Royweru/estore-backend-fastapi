from fastapi import APIRouter, Response, status
from fastapi.responses import JSONResponse

from app.cache.redis import ping_redis
from app.db.session import ping_database

router = APIRouter()


@router.get("/live", status_code=status.HTTP_200_OK)
async def liveness() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
async def readiness(response: Response) -> JSONResponse:
    db_ok = await ping_database()
    redis_ok = await ping_redis()
    ready = db_ok and redis_ok

    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return JSONResponse(status_code=response.status_code, content={
        "status": "ok" if ready else "degraded",
        "checks": {
            "database": "ok" if db_ok else "failed",
            "redis": "ok" if redis_ok else "failed",
        },
    })
