import hashlib
import hmac
import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.core.deps import TenantContext
from app.core.errors import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
)
from app.db.session import set_github_installation_context, set_tenant_context
from app.modules.ai.repository import AIRepository
from app.modules.github.client import GitHubClient, GitHubClientError, LiveGitHubClient
from app.modules.github.models import GitHubEvent, GitHubInstallation
from app.modules.github.repository import GitHubRepositoryStore
from app.modules.github.schemas import (
    ConnectInstallationRequest,
    GitHubItemResponse,
    InstallationResponse,
    ProjectGitHubSummaryResponse,
    RepositoryResponse,
    UpdateRepositoryRequest,
)
from app.modules.orgs.repository import OrgRepository
from app.modules.projects.service import ProjectService


def verify_webhook_signature(
    raw_body: bytes, signature_header: str | None, secret: str
) -> None:
    if not secret or not signature_header or not signature_header.startswith("sha256="):
        raise UnauthorizedError(
            "INVALID_SIGNATURE", "Invalid GitHub webhook signature."
        )
    expected = (
        "sha256="
        + hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    )
    if not signature_header.isascii() or not hmac.compare_digest(
        expected, signature_header
    ):
        raise UnauthorizedError(
            "INVALID_SIGNATURE", "Invalid GitHub webhook signature."
        )


def _parse_dt(val: object) -> datetime:
    if isinstance(val, str):
        return datetime.fromisoformat(val).astimezone(UTC)
    return datetime.now(UTC)


class GitHubService:
    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        client: GitHubClient | None = None,
    ) -> None:
        self.session = session
        self.settings = settings
        self.repo = GitHubRepositoryStore(session)
        self.org_repo = OrgRepository(session)
        self.project_service = ProjectService(session)
        self.client: GitHubClient | None
        if client is not None:
            self.client = client
        elif settings.github_app_id and settings.github_private_key:
            self.client = LiveGitHubClient(
                settings.github_app_id,
                settings.github_private_key.get_secret_value(),
            )
        else:
            self.client = None

    def _authorized_client(self, org_id: UUID, installation_id: int) -> GitHubClient:
        if self.settings.github_installation_orgs.get(installation_id) != org_id:
            raise ForbiddenError(
                "INSTALLATION_DENIED",
                "Installation is not configured for this organisation.",
            )
        if self.client is None:
            raise AppError(503, "GITHUB_UNAVAILABLE", "GitHub App is not configured.")
        return self.client

    async def connect_installation(
        self, tenant: TenantContext, payload: ConnectInstallationRequest
    ) -> InstallationResponse:
        client = self._authorized_client(tenant.org_id, payload.installation_id)
        existing = await self.repo.get_installation_by_external_id(
            payload.installation_id
        )
        if existing is not None and (
            existing.org_id != tenant.org_id or existing.status == "active"
        ):
            raise ConflictError(
                "INSTALLATION_EXISTS", "GitHub installation already connected."
            )
        if existing is not None:
            existing.status = "active"
            existing.disconnected_at = None
            existing.account_login = payload.account_login
            inst = existing
        else:
            inst = GitHubInstallation(
                org_id=tenant.org_id,
                installation_id=payload.installation_id,
                account_login=payload.account_login,
                connected_by_id=tenant.user_id,
            )
            self.session.add(inst)
            await self.session.flush()

        try:
            repos = await client.list_installation_repos(payload.installation_id)
        except GitHubClientError as exc:
            raise AppError(
                502, "GITHUB_UNAVAILABLE", "GitHub repository lookup failed."
            ) from exc
        for r in repos:
            lang = str(r.get("language") or "").strip().lower()
            skills = [lang] if lang else []
            await self.repo.upsert_repo(
                org_id=tenant.org_id,
                installation_fk_id=inst.id,
                repo_id=int(str(r["id"])),
                full_name=str(r["full_name"]),
                suggested_skills=skills,
            )

        await self.org_repo.add_audit_log(
            org_id=tenant.org_id,
            actor_user_id=tenant.user_id,
            action="github.connected",
            target_type="github_installation",
            target_id=inst.id,
            details={"installation_id": payload.installation_id},
        )
        return InstallationResponse.model_validate(inst)

    async def list_installations(self, org_id: UUID) -> list[InstallationResponse]:
        rows = await self.repo.list_installations(org_id)
        return [InstallationResponse.model_validate(r) for r in rows]

    async def disconnect_installation(
        self, tenant: TenantContext, installation_fk_id: UUID
    ) -> InstallationResponse:
        inst = await self.repo.get_installation(tenant.org_id, installation_fk_id)
        if inst is None:
            raise NotFoundError(
                "INSTALLATION_NOT_FOUND", "GitHub installation not found."
            )
        inst.status = "disconnected"
        inst.disconnected_at = datetime.now(UTC)
        client = self._authorized_client(tenant.org_id, inst.installation_id)
        try:
            await client.revoke_installation(inst.installation_id)
        except GitHubClientError as exc:
            raise AppError(
                502, "GITHUB_UNAVAILABLE", "GitHub disconnect failed."
            ) from exc
        await self.org_repo.add_audit_log(
            org_id=tenant.org_id,
            actor_user_id=tenant.user_id,
            action="github.disconnected",
            target_type="github_installation",
            target_id=inst.id,
            details={"installation_id": inst.installation_id},
        )
        return InstallationResponse.model_validate(inst)

    async def list_repositories(
        self, tenant: TenantContext
    ) -> list[RepositoryResponse]:
        rows = await self.repo.list_repos(
            tenant.org_id,
            None if tenant.role in ("owner", "admin") else tenant.membership_id,
        )
        return [RepositoryResponse.model_validate(r) for r in rows]

    async def update_repository(
        self,
        tenant: TenantContext,
        repo_uuid: UUID,
        payload: UpdateRepositoryRequest,
    ) -> RepositoryResponse:
        repo = await self.repo.get_repo(tenant.org_id, repo_uuid)
        if repo is None:
            raise NotFoundError("REPOSITORY_NOT_FOUND", "Repository not found.")
        if repo.project_id is not None:
            await self.project_service._require_project_access(
                tenant, repo.project_id, require_manage=True
            )
        if tenant.role not in ("owner", "admin") and (
            repo.project_id is None or "project_id" in payload.model_fields_set
        ):
            raise ForbiddenError()
        if payload.project_id is not None:
            await self.project_service._require_project_access(
                tenant, payload.project_id, require_manage=True
            )
        if "project_id" in payload.model_fields_set:
            repo.project_id = payload.project_id
        if payload.is_selected is not None:
            repo.is_selected = payload.is_selected
        if payload.suggested_skills is not None:
            repo.suggested_skills = [
                s.strip().lower() for s in payload.suggested_skills if s.strip()
            ]
        return RepositoryResponse.model_validate(repo)

    async def get_project_summary(
        self, tenant: TenantContext, project_id: UUID
    ) -> ProjectGitHubSummaryResponse:
        await self.project_service._require_project_access(tenant, project_id)
        items, repos = await self.repo.list_project_items(tenant.org_id, project_id)
        cycles = [i.cycle_time_hours for i in items if i.cycle_time_hours is not None]
        avg_cycle = round(sum(cycles) / len(cycles), 2) if cycles else None
        skills = sorted({s for r in repos for s in r.suggested_skills})
        return ProjectGitHubSummaryResponse(
            items=[GitHubItemResponse.model_validate(i) for i in items],
            avg_cycle_time_hours=avg_cycle,
            suggested_skills=skills,
        )

    async def process_webhook(
        self,
        raw_body: bytes,
        signature_header: str | None,
        delivery_id: str | None,
        event_type: str | None,
    ) -> dict[str, str]:
        secret = (
            self.settings.github_webhook_secret.get_secret_value()
            if self.settings.github_webhook_secret
            else ""
        )
        verify_webhook_signature(raw_body, signature_header, secret)
        if (
            not delivery_id
            or len(delivery_id) > 120
            or not event_type
            or len(event_type) > 60
        ):
            return {"status": "ignored"}

        payload: dict[str, Any] = json.loads(raw_body.decode("utf-8"))
        inst_data = payload.get("installation")
        if not isinstance(inst_data, dict) or "id" not in inst_data:
            return {"status": "ignored"}
        ext_inst_id = int(inst_data["id"])

        async with self.session.begin():
            await set_github_installation_context(self.session, ext_inst_id)
            inst = await self.repo.get_installation_by_external_id(ext_inst_id)
            if (
                inst is None
                or inst.status != "active"
                or self.settings.github_installation_orgs.get(ext_inst_id)
                != inst.org_id
            ):
                return {"status": "ignored"}

            await set_tenant_context(self.session, inst.org_id)
            existing_event = await self.repo.get_event_by_delivery(
                inst.org_id, delivery_id
            )
            if existing_event is not None:
                return {"status": "duplicate"}

            event = GitHubEvent(
                org_id=inst.org_id,
                installation_fk_id=inst.id,
                delivery_id=delivery_id,
                event_type=event_type,
                payload=payload,
            )
            self.session.add(event)
            await self.session.flush()
            job = await AIRepository(self.session).create_job(
                inst.org_id,
                None,
                inst.connected_by_id,
                "github_event",
                {"delivery_id": delivery_id},
            )
            return {"status": "queued", "job_id": str(job.id)}

    async def sync_event(self, org_id: UUID, delivery_id: str) -> dict[str, str]:
        event = await self.repo.get_event_by_delivery(org_id, delivery_id)
        if event is None:
            return {"status": "ignored"}
        payload: dict[str, Any] = event.payload
        event_type = event.event_type
        dict_installation = payload["installation"]
        if not isinstance(dict_installation, dict):
            return {"status": "ignored"}
        inst = await self.repo.get_installation_by_external_id(
            int(str(dict_installation["id"]))
        )
        if (
            inst is None
            or inst.org_id != org_id
            or inst.id != event.installation_fk_id
            or inst.status != "active"
            or self.settings.github_installation_orgs.get(inst.installation_id)
            != org_id
        ):
            return {"status": "ignored"}
        repo_data = payload.get("repository")
        if isinstance(repo_data, dict) and "id" in repo_data:
            lang = str(repo_data.get("language") or "").strip().lower()
            repo = await self.repo.upsert_repo(
                org_id=inst.org_id,
                installation_fk_id=inst.id,
                repo_id=int(repo_data["id"]),
                full_name=str(repo_data.get("full_name", "unknown/repo")),
                suggested_skills=[lang] if lang else [],
            )
            if event_type == "issues" and isinstance(payload.get("issue"), dict):
                issue = payload["issue"]
                opened_at = _parse_dt(issue.get("created_at"))
                closed_at = (
                    _parse_dt(issue["closed_at"]) if issue.get("closed_at") else None
                )
                updated_at = _parse_dt(issue.get("updated_at"))
                cycle = (
                    round((closed_at - opened_at).total_seconds() / 3600.0, 2)
                    if closed_at
                    else None
                )
                await self.repo.upsert_item(
                    org_id=inst.org_id,
                    repository_id=repo.id,
                    item_type="issue",
                    external_id=int(issue["id"]),
                    number=int(issue["number"]),
                    title=str(issue.get("title", "")),
                    state="closed" if issue.get("state") == "closed" else "open",
                    opened_at=opened_at,
                    closed_at=closed_at,
                    cycle_time_hours=cycle,
                    external_updated_at=updated_at,
                )
            elif event_type == "pull_request" and isinstance(
                payload.get("pull_request"), dict
            ):
                pr = payload["pull_request"]
                opened_at = _parse_dt(pr.get("created_at"))
                merged_at = _parse_dt(pr["merged_at"]) if pr.get("merged_at") else None
                closed_at = merged_at or (
                    _parse_dt(pr["closed_at"]) if pr.get("closed_at") else None
                )
                updated_at = _parse_dt(pr.get("updated_at"))
                state = (
                    "merged"
                    if merged_at is not None
                    else ("closed" if pr.get("state") == "closed" else "open")
                )
                cycle = (
                    round((closed_at - opened_at).total_seconds() / 3600.0, 2)
                    if closed_at
                    else None
                )
                await self.repo.upsert_item(
                    org_id=inst.org_id,
                    repository_id=repo.id,
                    item_type="pull_request",
                    external_id=int(pr["id"]),
                    number=int(pr["number"]),
                    title=str(pr.get("title", "")),
                    state=state,
                    opened_at=opened_at,
                    closed_at=closed_at,
                    cycle_time_hours=cycle,
                    external_updated_at=updated_at,
                )
        return {"status": "processed"}
