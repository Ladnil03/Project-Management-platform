import asyncio
from datetime import UTC, datetime, timedelta
from typing import Protocol

import httpx
import jwt


class GitHubClientError(Exception):
    pass


class GitHubClient(Protocol):
    async def list_installation_repos(
        self, installation_id: int
    ) -> list[dict[str, object]]: ...

    async def revoke_installation(self, installation_id: int) -> None: ...


class LiveGitHubClient:
    def __init__(self, app_id: str, private_key_pem: str) -> None:
        self.app_id = app_id
        self.private_key_pem = private_key_pem

    def _app_jwt(self) -> str:
        now = datetime.now(UTC)
        payload = {
            "iat": int((now - timedelta(seconds=60)).timestamp()),
            "exp": int((now + timedelta(minutes=9)).timestamp()),
            "iss": self.app_id,
        }
        return jwt.encode(payload, self.private_key_pem, algorithm="RS256")

    async def _installation_token(self, installation_id: int) -> str:
        headers = {
            "Authorization": f"Bearer {self._app_jwt()}",
            "Accept": "application/vnd.github+json",
        }
        url = (
            f"https://api.github.com/app/installations/{installation_id}/access_tokens"
        )
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(url, headers=headers)
        if resp.status_code >= 400:
            raise GitHubClientError(f"GitHub token exchange failed: {resp.status_code}")
        return str(resp.json()["token"])

    async def list_installation_repos(
        self, installation_id: int
    ) -> list[dict[str, object]]:
        if not self.app_id or not self.private_key_pem:
            return []
        token = await self._installation_token(installation_id)
        headers = {
            "Authorization": f"token {token}",
            "Accept": "application/vnd.github+json",
        }
        url = "https://api.github.com/installation/repositories"
        for attempt in range(3):
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get(url, headers=headers)
            if resp.status_code in (429, 502, 503) and attempt < 2:
                await asyncio.sleep(0.5 * (2**attempt))
                continue
            if resp.status_code >= 400:
                raise GitHubClientError(
                    f"GitHub repos fetch failed: {resp.status_code}"
                )
            data = resp.json()
            return list(data.get("repositories", []))
        return []

    async def revoke_installation(self, installation_id: int) -> None:
        if not self.app_id or not self.private_key_pem:
            return
        headers = {
            "Authorization": f"Bearer {self._app_jwt()}",
            "Accept": "application/vnd.github+json",
        }
        url = f"https://api.github.com/app/installations/{installation_id}"
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.delete(url, headers=headers)
        if response.status_code not in (204, 404):
            raise GitHubClientError("GitHub installation revocation failed.")


class MockGitHubClient:
    def __init__(self, repos: list[dict[str, object]] | None = None) -> None:
        self.repos = repos or []
        self.revoked_ids: list[int] = []

    async def list_installation_repos(
        self, installation_id: int
    ) -> list[dict[str, object]]:
        return self.repos

    async def revoke_installation(self, installation_id: int) -> None:
        self.revoked_ids.append(installation_id)
