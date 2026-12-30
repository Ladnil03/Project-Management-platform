import pytest
from pydantic import ValidationError
from sqlalchemy import URL

from app.config import Settings


def test_missing_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DB_PASSWORD", raising=False)
    monkeypatch.delenv("DATABASE_URL_ENV", raising=False)
    monkeypatch.setenv("REDIS_URL", "redis://localhost")
    monkeypatch.setenv("JWT_SECRET", "test-secret-for-unit-tests-only-32chars")
    settings = Settings()
    with pytest.raises(ValueError):
        _ = settings.database_url


def test_missing_jwt_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DB_PASSWORD", "example")
    monkeypatch.setenv("REDIS_URL", "redis://localhost")
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(ValidationError):
        Settings()


def test_runtime_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL_ENV", raising=False)
    monkeypatch.setenv("DB_USER", "pm_runtime")
    monkeypatch.setenv("DB_PASSWORD", "example@/:")
    monkeypatch.setenv("REDIS_URL", "redis://localhost")
    monkeypatch.setenv("JWT_SECRET", "super-secret-jwt-value-for-testing")
    settings = Settings()
    assert isinstance(settings.database_url, URL)
    assert settings.database_url.username == "pm_runtime"
    assert settings.database_url.password == "example@/:"
    assert "example@/:" not in repr(settings)
    assert "super-secret-jwt-value-for-testing" not in repr(settings)


def test_neon_database_url_normalization(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "DATABASE_URL_ENV",
        "postgresql://user:pass@ep-cool-123.us-east-2.aws.neon.tech/neondb?sslmode=require&channel_binding=require",
    )
    monkeypatch.setenv("REDIS_URL", "rediss://default:tok@upstash.io:6379")
    monkeypatch.setenv("JWT_SECRET", "super-secret-jwt-value-for-testing")
    settings = Settings()
    assert str(settings.database_url).startswith("postgresql+asyncpg://")
    assert "sslmode" not in str(settings.database_url)
    assert settings.db_connect_args == {"ssl": True}
