import pytest
from pydantic import ValidationError

from app.config import Settings


def test_missing_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DB_PASSWORD", raising=False)
    monkeypatch.setenv("REDIS_URL", "redis://localhost")
    with pytest.raises(ValidationError):
        Settings()


def test_runtime_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DB_PASSWORD", "example@/:")
    monkeypatch.setenv("REDIS_URL", "redis://localhost")
    settings = Settings()
    assert settings.database_url.username == "pm_runtime"
    assert settings.database_url.password == "example@/:"
    assert "example@/:" not in repr(settings)
