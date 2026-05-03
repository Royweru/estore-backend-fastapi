from app.main import app


def test_core_commerce_paths_exist_in_openapi() -> None:
    paths = app.openapi()["paths"]

    assert "/api/v1/cart" in paths
    assert "get" in paths["/api/v1/cart"]
    assert "delete" in paths["/api/v1/cart"]

    assert "/api/v1/cart/items" in paths
    assert "post" in paths["/api/v1/cart/items"]

    assert "/api/v1/cart/items/{item_id}" in paths
    assert "patch" in paths["/api/v1/cart/items/{item_id}"]
    assert "delete" in paths["/api/v1/cart/items/{item_id}"]

    assert "/api/v1/checkout/initialize" in paths
    assert "post" in paths["/api/v1/checkout/initialize"]

    assert "/api/v1/payments/{reference}" in paths
    assert "get" in paths["/api/v1/payments/{reference}"]
