from fastapi.testclient import TestClient

from app.main import app


def test_metrics_endpoint_exposes_custom_metrics() -> None:
    client = TestClient(app)
    response = client.get("/api/v1/observability/metrics")

    assert response.status_code == 200
    assert "text/plain" in response.headers.get("content-type", "")
    assert "estore_http_requests_total" in response.text
    assert "estore_http_request_duration_seconds" in response.text
    assert "estore_checkout_initialize_total" in response.text
    assert "estore_payment_webhook_events_total" in response.text


def test_info_endpoint_has_operational_metadata() -> None:
    client = TestClient(app)
    response = client.get("/api/v1/observability/info")

    assert response.status_code == 200
    payload = response.json()
    assert "release" in payload
    assert "commit_sha" in payload
    assert "instance" in payload
