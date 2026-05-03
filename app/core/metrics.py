from __future__ import annotations

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

REQUEST_COUNT = Counter(
    "estore_http_requests_total",
    "Total number of HTTP requests",
    ["method", "path", "status_code"],
)

REQUEST_DURATION = Histogram(
    "estore_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.2, 0.5, 1, 2, 5),
)

CHECKOUT_INITIALIZE_COUNT = Counter(
    "estore_checkout_initialize_total",
    "Checkout initialization attempts grouped by result",
    ["result"],
)

PAYMENT_WEBHOOK_COUNT = Counter(
    "estore_payment_webhook_events_total",
    "Payment webhook events grouped by event type and processed status",
    ["event_type", "processed"],
)

PENDING_CHECKOUT_AGE = Histogram(
    "estore_checkout_pending_age_seconds",
    "Age in seconds of pending checkout sessions that are resumed",
    buckets=(30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 14400),
)


def observe_http_request(method: str, path: str, status_code: int, duration_seconds: float) -> None:
    REQUEST_COUNT.labels(method=method, path=path, status_code=str(status_code)).inc()
    REQUEST_DURATION.labels(method=method, path=path).observe(duration_seconds)


def observe_checkout_initialize(result: str) -> None:
    CHECKOUT_INITIALIZE_COUNT.labels(result=result).inc()


def observe_payment_webhook(event_type: str, processed: bool) -> None:
    PAYMENT_WEBHOOK_COUNT.labels(event_type=event_type, processed=str(processed).lower()).inc()


def observe_pending_checkout_age(age_seconds: float) -> None:
    if age_seconds < 0:
        age_seconds = 0.0
    PENDING_CHECKOUT_AGE.observe(age_seconds)


def render_metrics() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST
