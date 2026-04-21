from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.main import app


def _sample_product() -> dict[str, object]:
    now = datetime.now(UTC).isoformat()
    return {
        "id": "prod_1",
        "category_id": "cat_1",
        "size_id": "size_1",
        "name": "Black Tee",
        "description": "A premium tee",
        "price": 1500.0,
        "color": "black",
        "is_featured": True,
        "is_archived": False,
        "created_at": now,
        "updated_at": now,
        "category": {
            "id": "cat_1",
            "name": "Tshirts",
            "created_at": now,
            "updated_at": now,
        },
        "size": {
            "id": "size_1",
            "name": "Medium",
            "value": "M",
            "created_at": now,
            "updated_at": now,
        },
        "images": [
            {
                "id": "img_1",
                "product_id": "prod_1",
                "url": "https://example.com/image.jpg",
                "created_at": now,
                "updated_at": now,
            }
        ],
    }


def test_get_products_from_cache(monkeypatch) -> None:
    from app.api.v1.endpoints import catalog

    cached = {
        "items": [_sample_product()],
        "total": 1,
        "page": 1,
        "page_size": 20,
        "total_pages": 1,
        "sort": "newest",
    }

    async def fake_get_cached_json(_: str):
        return cached

    monkeypatch.setattr(catalog, "get_cached_json", fake_get_cached_json)

    client = TestClient(app)
    response = client.get("/api/v1/catalog/products")

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert payload["items"][0]["id"] == "prod_1"


def test_get_product_not_found(monkeypatch) -> None:
    from app.api.v1.endpoints import catalog

    async def fake_get_cached_json(_: str):
        return None

    async def fake_get_product_by_id(*_, **__):
        return None

    monkeypatch.setattr(catalog, "get_cached_json", fake_get_cached_json)
    monkeypatch.setattr(catalog, "get_product_by_id", fake_get_product_by_id)

    client = TestClient(app)
    response = client.get("/api/v1/catalog/products/missing")

    assert response.status_code == 404
    payload = response.json()
    assert payload["error"]["message"] == "Product not found"
    assert payload["error"]["code"] == "NOT_FOUND"
