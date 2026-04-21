from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.main import app


class _FakeRateLimitRedis:
    def __init__(self, count: int):
        self.count = count

    async def incr(self, _: str) -> int:
        self.count += 1
        return self.count

    async def expire(self, _: str, __: int) -> bool:
        return True


def test_error_envelope_includes_request_id() -> None:
    client = TestClient(app)
    response = client.get("/api/v1/auth/me", headers={"X-Request-ID": "req-123"})

    assert response.status_code == 401
    payload = response.json()
    assert payload["request_id"] == "req-123"
    assert payload["error"]["code"] == "UNAUTHORIZED"
    assert response.headers["x-request-id"] == "req-123"


def test_auth_rate_limit_returns_429(monkeypatch) -> None:
    from app.api.deps import rate_limit

    fake_redis = _FakeRateLimitRedis(count=10)
    monkeypatch.setattr(rate_limit, "get_redis", lambda: fake_redis)

    client = TestClient(app)
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "user@example.com", "password": "password123"},
    )

    assert response.status_code == 429
    payload = response.json()
    assert payload["error"]["code"] == "RATE_LIMITED"


def test_webhook_rejects_stale_event(monkeypatch) -> None:
    from app.api.v1.endpoints import commerce

    old_time = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
    monkeypatch.setattr(commerce, "verify_paystack_signature", lambda *_: True)

    client = TestClient(app)
    response = client.post(
        "/api/v1/payments/webhooks/paystack",
        json={
            "id": "evt_stale",
            "event": "charge.success",
            "data": {"reference": "ref_1", "paid_at": old_time},
        },
        headers={"x-paystack-signature": "sig"},
    )

    assert response.status_code == 400
    payload = response.json()
    assert payload["error"]["message"] == "Stale webhook event"
    assert payload["error"]["code"] == "BAD_REQUEST"
