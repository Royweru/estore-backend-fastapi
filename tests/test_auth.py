from datetime import UTC, datetime
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.main import app
from app.models import UserRole


def _sample_user() -> SimpleNamespace:
    now = datetime.now(UTC)
    return SimpleNamespace(
        id="user_1",
        email="user@example.com",
        full_name="Test User",
        role=UserRole.customer,
        is_active=True,
        created_at=now,
        updated_at=now,
    )


def test_me_requires_access_cookie() -> None:
    client = TestClient(app)
    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401
    payload = response.json()
    assert payload["error"]["message"] == "Missing access token"
    assert payload["error"]["code"] == "UNAUTHORIZED"


def test_refresh_requires_refresh_cookie() -> None:
    client = TestClient(app)
    response = client.post("/api/v1/auth/refresh")

    assert response.status_code == 401
    payload = response.json()
    assert payload["error"]["message"] == "Missing refresh token"
    assert payload["error"]["code"] == "UNAUTHORIZED"


def test_login_sets_auth_cookies(monkeypatch) -> None:
    from app.api.v1.endpoints import auth

    user = _sample_user()

    async def fake_authenticate_user(*_, **__):
        return user

    async def fake_create_refresh_token_record(*_, **__):
        return None

    monkeypatch.setattr(auth, "authenticate_user", fake_authenticate_user)
    monkeypatch.setattr(auth, "create_refresh_token_record", fake_create_refresh_token_record)
    monkeypatch.setattr(auth, "generate_token_id", lambda: "refresh_jti")
    monkeypatch.setattr(auth, "create_access_token", lambda *_: "access.token")
    monkeypatch.setattr(auth, "create_refresh_token", lambda *_: "refresh.token")

    client = TestClient(app)
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "user@example.com", "password": "password123"},
    )

    assert response.status_code == 200
    assert response.json()["user"]["id"] == "user_1"

    set_cookie_headers = response.headers.get_list("set-cookie")
    assert any("access_token=access.token" in header for header in set_cookie_headers)
    assert any("refresh_token=refresh.token" in header for header in set_cookie_headers)


def test_logout_clears_cookies() -> None:
    client = TestClient(app)
    response = client.post("/api/v1/auth/logout")

    assert response.status_code == 200
    assert response.json()["status"] == "logged_out"

    set_cookie_headers = response.headers.get_list("set-cookie")
    assert any("access_token=" in header for header in set_cookie_headers)
    assert any("refresh_token=" in header for header in set_cookie_headers)
