from fastapi.testclient import TestClient

from app.main import app


def test_liveness() -> None:
    client = TestClient(app)
    response = client.get("/api/v1/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_degraded_returns_503(monkeypatch) -> None:
    from app.api.v1.endpoints import health

    async def _db_fail() -> bool:
        return False

    async def _redis_ok() -> bool:
        return True

    monkeypatch.setattr(health, "ping_database", _db_fail)
    monkeypatch.setattr(health, "ping_redis", _redis_ok)

    client = TestClient(app)
    response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    payload = response.json()
    assert payload["status"] == "degraded"
    assert payload["checks"]["database"] == "failed"
