from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Estore API"
    app_version: str = "0.1.0"
    app_env: str = "development"
    release: str = "local"
    commit_sha: str = "dev"
    instance_name: str = "estore-api"
    debug: bool = False

    api_v1_prefix: str = "/api/v1"
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    database_url: str = "postgresql+psycopg://estore:estore@localhost:5432/estore"

    @property
    def async_database_url(self) -> str:
        from urllib.parse import urlparse, urlunparse
        url = self.database_url
        parsed = urlparse(url)
        url = urlunparse((parsed.scheme, parsed.netloc, parsed.path, parsed.params, "", parsed.fragment))

        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+psycopg://", 1)
        elif url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+psycopg://", 1)
        elif url.startswith("postgresql+asyncpg://"):
            url = url.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
        return url

    redis_url: str = "redis://localhost:6379/0"

    jwt_secret: str = "change-me"
    jwt_algorithm: str = "HS256"
    access_token_ttl_min: int = 15
    refresh_token_ttl_days: int = 30
    access_cookie_name: str = "access_token"
    refresh_cookie_name: str = "refresh_token"
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    cookie_domain: str | None = None

    paystack_secret_key: str = ""
    paystack_webhook_secret: str = ""
    paystack_base_url: str = "https://api.paystack.co"
    paystack_callback_url: str | None = None
    paystack_currency: str = "KES"
    paystack_webhook_max_age_seconds: int = 900

    auth_rate_limit_max_requests: int = 10
    auth_rate_limit_window_seconds: int = 60
    webhook_rate_limit_max_requests: int = 60
    webhook_rate_limit_window_seconds: int = 60

    checkout_pending_expiry_minutes: int = 30
    checkout_idempotency_ttl_seconds: int = 900

    csrf_enforce: bool = False
    csrf_cookie_name: str = "csrf_token"
    csrf_header_name: str = "X-CSRF-Token"
    csrf_exempt_paths: list[str] = Field(
        default_factory=lambda: [
            "/api/v1/auth/login",
            "/api/v1/auth/register",
            "/api/v1/auth/refresh",
            "/api/v1/auth/logout",
            "/api/v1/payments/webhooks/paystack",
            "/api/v1/health/live",
            "/api/v1/health/ready",
        ]
    )

    def is_production_like(self) -> bool:
        return self.app_env.lower() not in {"development", "dev", "local", "test", "testing"}

    def validate_runtime(self) -> None:
        if self.cookie_samesite == "none" and not self.cookie_secure:
            raise ValueError("cookie_secure must be true when cookie_samesite is 'none'")

        if not self.is_production_like():
            return

        weak_secrets = {"", "change-me", "changeme", "secret", "password", "default"}
        normalized_secret = self.jwt_secret.strip().lower()
        if normalized_secret in weak_secrets or len(self.jwt_secret.strip()) < 32:
            raise ValueError("jwt_secret is too weak for non-development environments")

        if "*" in self.cors_origins:
            raise ValueError("Wildcard cors_origins is not allowed in non-development environments")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
