from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.api.deps.auth import get_current_admin, get_current_user
from app.db.session import get_db_session
from app.main import app
from app.models import UserRole


def _user(role: UserRole) -> SimpleNamespace:
    now = datetime.now(UTC)
    return SimpleNamespace(
        id="user_1",
        email="user@example.com",
        full_name="User",
        role=role,
        is_active=True,
        created_at=now,
        updated_at=now,
    )


def _order_obj(order_id: str = "order_1") -> SimpleNamespace:
    now = datetime.now(UTC)
    return SimpleNamespace(
        id=order_id,
        user_id="user_1",
        status="pending",
        total_amount=Decimal("1000.00"),
        currency="KES",
        created_at=now,
        updated_at=now,
        items=[],
        payment=None,
    )


async def _fake_db_session():
    yield None


def test_orders_requires_auth() -> None:
    client = TestClient(app)
    response = client.get("/api/v1/orders")
    assert response.status_code == 401


def test_user_orders_list_success(monkeypatch) -> None:
    from app.api.v1.endpoints import orders

    async def _fake_current_user():
        return _user(UserRole.customer)

    async def _fake_list_orders_for_user(*_, **__):
        return {
            "items": [_order_obj()],
            "total": 1,
            "page": 1,
            "page_size": 20,
            "total_pages": 1,
        }

    app.dependency_overrides[get_current_user] = _fake_current_user
    app.dependency_overrides[get_db_session] = _fake_db_session
    monkeypatch.setattr(orders, "list_orders_for_user", _fake_list_orders_for_user)

    client = TestClient(app)
    response = client.get("/api/v1/orders")

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert payload["items"][0]["id"] == "order_1"

    app.dependency_overrides.clear()


def test_admin_orders_forbidden_for_non_admin() -> None:
    async def _fake_current_admin():
        from fastapi import HTTPException

        raise HTTPException(status_code=403, detail="Admin access required")

    app.dependency_overrides[get_current_admin] = _fake_current_admin
    app.dependency_overrides[get_db_session] = _fake_db_session

    client = TestClient(app)
    response = client.get("/api/v1/admin/orders")

    assert response.status_code == 403

    app.dependency_overrides.clear()


def test_admin_orders_list_success(monkeypatch) -> None:
    from app.api.v1.endpoints import orders

    async def _fake_current_admin():
        return _user(UserRole.admin)

    async def _fake_list_orders_admin(*_, **__):
        return {
            "items": [_order_obj("order_admin")],
            "total": 1,
            "page": 1,
            "page_size": 20,
            "total_pages": 1,
        }

    app.dependency_overrides[get_current_admin] = _fake_current_admin
    app.dependency_overrides[get_db_session] = _fake_db_session
    monkeypatch.setattr(orders, "list_orders_admin", _fake_list_orders_admin)

    client = TestClient(app)
    response = client.get("/api/v1/admin/orders")

    assert response.status_code == 200
    assert response.json()["items"][0]["id"] == "order_admin"

    app.dependency_overrides.clear()
