from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import httpx
import jwt
import pytest
from pydantic import ValidationError
from redis.exceptions import RedisError

from app.config import HttpSettings, Settings
from app.core.errors import AppError, RateLimitError, UnauthorizedError
from app.core.rate_limit import enforce_auth_rate_limit
from app.core.security import decode_access_token
from app.main import app
from app.modules.allocation.embeddings import (
    MockEmbeddingProvider,
    configured_embedder,
    is_legacy_embedding,
)
from app.modules.allocation.models import Skill
from app.modules.allocation.schemas import (
    CreateLeaveRequest,
    SetAvailabilityRequest,
    SetUserSkillsRequest,
)
from app.modules.allocation.service import AllocationService


def test_invalid_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REDIS_URL", "redis://localhost")
    monkeypatch.setenv("JWT_SECRET", "short")
    with pytest.raises(ValidationError):
        Settings()
    monkeypatch.setenv("JWT_SECRET", "s" * 40)
    monkeypatch.setenv("REDIS_URL", "redis://example.upstash.io")
    with pytest.raises(ValidationError):
        Settings()
    monkeypatch.setenv("CORS_ORIGINS", '["*"]')
    with pytest.raises(ValidationError):
        HttpSettings()


def test_jwt_must_expire() -> None:
    secret = "unit-test-secret-value-for-hmac-checks"
    token = jwt.encode(
        {"type": "access", "sub": str(uuid4()), "iat": 1000}, secret, algorithm="HS256"
    )
    with pytest.raises(UnauthorizedError):
        decode_access_token(token, secret)


async def test_rejected_credentials_are_redacted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(app.state, "session_factory", MagicMock(), raising=False)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "user@example.com",
                "password": "private",
                "full_name": "Test",
            },
        )
        assert response.status_code == 422
        assert response.headers["cache-control"] == "no-store"
        assert "private" not in response.text
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_rate_limit_transaction_and_outage() -> None:
    req = MagicMock()
    req.client.host = "127.0.0.1"
    req.app.state.settings.auth_rate_limit_per_minute = 2
    redis = req.app.state.redis
    pipe = MagicMock()
    redis.pipeline.return_value.__aenter__.return_value = pipe
    pipe.execute = AsyncMock(side_effect=[[1, True], [3, False], RedisError("private")])
    await enforce_auth_rate_limit(req, "login")
    redis.pipeline.assert_called_once_with(transaction=True)
    pipe.expire.assert_called_once_with("ratelimit:auth:login:127.0.0.1", 60, nx=True)
    with pytest.raises(RateLimitError):
        await enforce_auth_rate_limit(req, "login")
    with pytest.raises(AppError) as exc:
        await enforce_auth_rate_limit(req, "login")
    assert exc.value.status_code == 503


def test_bounded_allocation_inputs() -> None:
    with pytest.raises(ValidationError):
        CreateLeaveRequest.model_validate(
            {"start_date": "1900-01-01", "end_date": "9999-12-31"}
        )
    with pytest.raises(ValidationError):
        SetAvailabilityRequest.model_validate(
            {"days": [{"weekday": 1, "hours_per_day": 2}] * 2}
        )
    with pytest.raises(ValidationError):
        SetUserSkillsRequest(skills=["x" * 1000])


async def test_placeholder_vectors_are_excluded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("SKILL_MODEL_PATH", raising=False)
    configured_embedder.cache_clear()
    skill = Skill(name="python", embedding=MockEmbeddingProvider().embed("python"))
    assert skill.embedding is not None and is_legacy_embedding(skill.embedding)
    assert await AllocationService(MagicMock())._vectors([skill]) == []
    model = MagicMock()
    model.embed.return_value = [1.0] + [0.0] * 383
    vectors = await AllocationService(MagicMock(), model)._vectors([skill])
    assert vectors == [model.embed.return_value]
    assert not is_legacy_embedding(vectors[0])
