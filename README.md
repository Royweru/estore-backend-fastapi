# Estore Backend (Phase 6)

FastAPI backend foundation for Estore ecommerce.

## Stack

- FastAPI + Uvicorn
- PostgreSQL + SQLAlchemy async + Alembic
- Redis (minimal server cache layer)
- Pydantic Settings
- Ruff, Black, Mypy, Pytest

## Quick Start

1. Copy env file:

```bash
cp .env.example .env
```

2. Install dependencies:

```bash
pip install -e .[dev]
```

Alternative (requirements files):

```bash
pip install -r requirements-dev.txt
```

3. Run database and redis with Docker:

```bash
docker compose up db redis -d
```

4. Run migrations:

```bash
alembic upgrade head
```

5. Start API:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## Health Endpoints

- `GET /api/v1/health/live`
- `GET /api/v1/health/ready`
- `GET /api/v1/meta`

## Observability Endpoints

- `GET /api/v1/observability/metrics`
- `GET /api/v1/observability/info`

## Catalog Endpoints (Read)

- `GET /api/v1/catalog/categories`
- `GET /api/v1/catalog/sizes`
- `GET /api/v1/catalog/products`
- `GET /api/v1/catalog/products/{product_id}`

## Auth Endpoints (JWT Cookies)

- `POST /api/v1/auth/register`
- `POST /api/v1/auth/login`
- `POST /api/v1/auth/refresh`
- `POST /api/v1/auth/logout`
- `POST /api/v1/auth/logout-all`
- `GET /api/v1/auth/me`

## Commerce Endpoints

- `GET /api/v1/cart`
- `POST /api/v1/cart/items`
- `PATCH /api/v1/cart/items/{item_id}`
- `DELETE /api/v1/cart/items/{item_id}`
- `DELETE /api/v1/cart`
- `POST /api/v1/checkout/initialize`
- `POST /api/v1/payments/webhooks/paystack`

### Checkout Cart Behavior

- `POST /api/v1/checkout/initialize` creates pending order/payment but does not clear cart.
- `POST /api/v1/checkout/initialize` supports `Idempotency-Key` for safe client retries.
- Pending checkout sessions are reused while fresh and stale pending sessions are auto-cancelled.
- Cart reconciliation happens after confirmed `charge.success` webhook processing.
- Webhook processing remains idempotent via `payment_events.event_key`.

## Orders and Payments Visibility

- `GET /api/v1/orders`
- `GET /api/v1/orders/{order_id}`
- `GET /api/v1/payments/{reference}`
- `GET /api/v1/admin/orders`
- `GET /api/v1/admin/orders/{order_id}`
- `GET /api/v1/admin/payments`

## Hardening Notes

- Standardized API error envelope with request id for all non-2xx responses.
- Redis-backed rate limiting on auth and Paystack webhook endpoints.
- Webhook freshness check (`PAYSTACK_WEBHOOK_MAX_AGE_SECONDS`) to reject stale events.
- Optional CSRF enforcement (`CSRF_ENFORCE=true`) with double-submit token header/cookie.
- Runtime config validation blocks weak JWT secrets and wildcard CORS in non-development envs.
- Prometheus metrics for request count/latency, checkout initialize outcomes, pending checkout age, and payment webhooks.
- Readiness endpoint now returns `503` when dependencies are degraded.

### Product Query Parameters

- `category_id`
- `size_id`
- `featured`
- `query`
- `page` (default `1`)
- `page_size` (default `20`, max `100`)
- `sort` (`newest | oldest | price_asc | price_desc`)
- `include_archived` (default `false`)

## Make Targets

- `make run`
- `make lint`
- `make format`
- `make typecheck`
- `make test`
- `make migrate-up`
- `make migrate-down`
- `make backup-db`
- `make restore-db BACKUP_FILE=...`
- `make openapi-export`
- `make openapi-check`

## Operations

- Operational runbook: `OPERATIONS.md`
