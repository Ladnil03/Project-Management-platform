from urllib.parse import parse_qs, urlencode, urlparse, urlunparse
from uuid import UUID

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


def _normalize_asyncpg_url(raw_url: str) -> tuple[str, bool]:
    """Convert postgresql:// URL to postgresql+asyncpg:// and detect SSL requirement."""
    parsed = urlparse(raw_url)
    scheme = (
        "postgresql+asyncpg" if parsed.scheme.startswith("postgres") else parsed.scheme
    )
    qs = parse_qs(parsed.query)
    ssl_mode = qs.pop("sslmode", [""])[0].lower()
    qs.pop("channel_binding", None)
    if scheme != "postgresql+asyncpg" or not parsed.hostname:
        raise ValueError("A PostgreSQL connection URL is required.")
    use_ssl = ssl_mode in (
        "require",
        "verify-ca",
        "verify-full",
    ) or parsed.hostname.endswith(".neon.tech")
    clean_query = urlencode(qs, doseq=True)
    clean_url = urlunparse(parsed._replace(scheme=scheme, query=clean_query))
    return clean_url, use_ssl


class DbSettings(BaseSettings):
    model_config = SettingsConfigDict(hide_input_in_errors=True)
    db_host: str = "db"
    db_port: int = 5432
    db_name: str = "pm"
    db_user: str = "pm_runtime"
    db_password: SecretStr | None = None
    db_ssl: bool = False
    database_url_env: SecretStr | None = None

    @property
    def database_url(self) -> URL | str:
        if (
            self.database_url_env is not None
            and self.database_url_env.get_secret_value()
        ):
            url, _ = _normalize_asyncpg_url(self.database_url_env.get_secret_value())
            return url
        if not self.db_password:
            raise ValueError("Set DB_PASSWORD or DATABASE_URL_ENV.")
        return URL.create(
            "postgresql+asyncpg",
            username=self.db_user,
            password=self.db_password.get_secret_value(),
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )

    @property
    def db_connect_args(self) -> dict[str, object]:
        use_ssl = self.db_ssl
        is_pooler = False
        if (
            self.database_url_env is not None
            and self.database_url_env.get_secret_value()
        ):
            raw = self.database_url_env.get_secret_value()
            _, url_ssl = _normalize_asyncpg_url(raw)
            use_ssl = use_ssl or url_ssl
            is_pooler = "-pooler." in (urlparse(raw).hostname or "")
        args: dict[str, object] = {}
        if use_ssl:
            args["ssl"] = True
        if is_pooler:
            args["statement_cache_size"] = 0
        return args


class HttpSettings(BaseSettings):
    model_config = SettingsConfigDict(hide_input_in_errors=True)
    cors_origins: list[str] = ["http://localhost:5173"]
    cookie_secure: bool = False

    @field_validator("cors_origins")
    @classmethod
    def validate_origins(cls, origins: list[str]) -> list[str]:
        for origin in origins:
            url = urlparse(origin)
            if (
                url.scheme not in ("http", "https")
                or not url.hostname
                or "*" in origin
                or url.username
                or url.password
                or url.path
                or url.query
                or url.fragment
            ):
                raise ValueError(
                    "CORS requires explicit HTTP(S) origins without paths."
                )
        return origins


class Settings(DbSettings, HttpSettings):
    redis_url: SecretStr
    jwt_secret: SecretStr
    access_token_expire_minutes: int = Field(default=15, gt=0)
    refresh_token_expire_days: int = Field(default=14, gt=0)
    auth_rate_limit_per_minute: int = Field(default=20, gt=0)

    @field_validator("jwt_secret")
    @classmethod
    def validate_secret(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value().strip().encode()) < 32:
            raise ValueError("JWT_SECRET must contain at least 32 bytes.")
        return value

    @field_validator("redis_url")
    @classmethod
    def validate_redis(cls, value: SecretStr) -> SecretStr:
        url = urlparse(value.get_secret_value())
        if not url.hostname or url.scheme not in ("redis", "rediss"):
            raise ValueError("Use a Redis connection URL.")
        if url.hostname.endswith(".upstash.io") and url.scheme != "rediss":
            raise ValueError("Use TLS for Upstash Redis.")
        return value

    groq_api_key: SecretStr | None = None
    llm_model: str = "openai/gpt-oss-120b"
    llm_timeout_seconds: int = 30
    ai_daily_org_limit: int = 50
    github_installation_orgs: dict[int, UUID] = {}
    github_app_id: str | None = None
    github_private_key: SecretStr | None = None
    github_webhook_secret: SecretStr | None = None
    sentry_dsn: str | None = None
