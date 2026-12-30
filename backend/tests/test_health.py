from unittest.mock import AsyncMock

import httpx
import pytest

from app.main import app


@pytest.mark.asyncio
async def test_health(monkeypatch: pytest.MonkeyPatch) -> None:
    probe = AsyncMock()
    monkeypatch.setattr(app.state, "probe", probe, raising=False)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        live = await client.get("/api/v1/health/live")
        assert live.json() == {"status": "alive"}
        probe.assert_not_called()
        ready = await client.get("/api/v1/health/ready")
        assert ready.json() == {"status": "ready"}
        assert ready.headers["X-Request-ID"] != live.headers["X-Request-ID"]
        probe.side_effect = TimeoutError("private")
        failed = await client.get("/api/v1/health/ready")
        assert failed.status_code == 503
        assert failed.json()["error"]["request_id"] == failed.headers["X-Request-ID"]
        assert "private" not in failed.text

        probe.side_effect = KeyError("secret-key")
        crashed = await client.get("/api/v1/health/ready")
        assert crashed.status_code == 500
        assert crashed.json()["error"]["code"] == "INTERNAL_ERROR"
        assert crashed.json()["error"]["request_id"] == crashed.headers["X-Request-ID"]
        assert "secret-key" not in crashed.text
