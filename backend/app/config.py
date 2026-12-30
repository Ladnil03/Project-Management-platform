from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from pydantic import SecretStr
from pydantic_settings import BaseSettings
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
    use_ssl = ssl_mode in ("require", "verify-ca", "verify-full")
    clean_query = urlencode(qs, doseq=True)
    clean_url = urlunparse(parsed._replace(scheme=scheme, query=clean_query))
    return clean_url, use_ssl


class DbSettings(BaseSettings):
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
        if self.db_password is None:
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
            is_pooler = "-pooler" in raw
        args: dict[str, object] = {}
        if use_ssl:
            args["ssl"] = "require"
        if is_pooler:
            args["statement_cache_size"] = 0
        return args


class Settings(DbSettings):
    redis_url: SecretStr
    jwt_secret: SecretStr
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 14
    cookie_secure: bool = False
    cors_origins: list[str] = ["http://localhost:5173"]
    auth_rate_limit_per_minute: int = 20
    groq_api_key: SecretStr | None = None
    llm_model: str = "openai/gpt-oss-120b"
    llm_timeout_seconds: int = 30
    ai_daily_org_limit: int = 50
    github_app_id: str | None = None
    github_private_key: SecretStr | None = None
    github_webhook_secret: SecretStr | None = None
    sentry_dsn: str | None = None
