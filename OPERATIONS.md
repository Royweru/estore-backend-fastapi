# Operations Runbook

## Health and Observability

- Liveness: `GET /api/v1/health/live`
- Readiness: `GET /api/v1/health/ready` (returns `503` when degraded)
- Metrics: `GET /api/v1/observability/metrics`
- Build info: `GET /api/v1/observability/info`

## Alerting Baseline

- **Readiness failures**: alert if readiness fails for 3 consecutive checks.
- **High 5xx rate**: alert if `5xx` responses exceed 2% for 5 minutes.
- **P95 latency**: alert if P95 exceeds 800ms for 10 minutes.
- **Webhook failures**: alert on repeated `400/401` from `/api/v1/payments/webhooks/paystack`.
- **Checkout retries**: monitor `estore_checkout_initialize_total{result="idempotent_hit"}` for spikes.
- **Stuck checkout sessions**: monitor `estore_checkout_pending_age_seconds` p95/p99.
- **Webhook processing ratio**: monitor `estore_payment_webhook_events_total{processed="false"}` for unusual growth.

## Backup and Restore

- Create backup:

```bash
make backup-db
```

- Restore backup:

```bash
make restore-db BACKUP_FILE=backups/estore_YYYYMMDDHHMMSS.sql
```

## Deployment Guardrails

- Run checks before deployment:

```bash
make lint && make typecheck && make test
```

- Confirm migrations are reversible before production rollout.
- Roll out with health checks enabled and automated rollback on readiness failures.
- For non-development environments, set strong `JWT_SECRET` (>= 32 chars) and explicit `CORS_ORIGINS`.
- If `CSRF_ENFORCE=true`, ensure browser clients send `X-CSRF-Token` from `csrf_token` cookie on unsafe methods.
