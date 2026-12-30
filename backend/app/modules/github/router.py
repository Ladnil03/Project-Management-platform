from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from app.core.deps import SessionDep, TenantContext, TenantDep, require_roles
from app.core.errors import AppError
from app.modules.github.schemas import (
    ConnectInstallationRequest,
    InstallationResponse,
    ProjectGitHubSummaryResponse,
    RepositoryResponse,
    UpdateRepositoryRequest,
)
from app.modules.github.service import GitHubService

router = APIRouter(prefix="/api/v1", tags=["github"])

AdminOrOwnerDep = Annotated[TenantContext, Depends(require_roles("owner", "admin"))]
ManagerPlusDep = Annotated[
    TenantContext, Depends(require_roles("owner", "admin", "manager"))
]


@router.post("/github/webhooks")
async def github_webhook(request: Request, session: SessionDep) -> dict[str, str]:
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 25 * 1024 * 1024:
            raise AppError(413, "PAYLOAD_TOO_LARGE", "Webhook payload too large.")
        body.extend(chunk)
    raw_body = bytes(body)
    return await GitHubService(session, request.app.state.settings).process_webhook(
        raw_body=raw_body,
        signature_header=request.headers.get("X-Hub-Signature-256"),
        delivery_id=request.headers.get("X-GitHub-Delivery"),
        event_type=request.headers.get("X-GitHub-Event"),
    )


@router.get(
    "/orgs/{org_id}/github/installations",
    response_model=list[InstallationResponse],
)
async def list_installations(
    request: Request, tenant: AdminOrOwnerDep
) -> list[InstallationResponse]:
    return await GitHubService(
        tenant.session, request.app.state.settings
    ).list_installations(tenant.org_id)


@router.post(
    "/orgs/{org_id}/github/installations",
    response_model=InstallationResponse,
    status_code=201,
)
async def connect_installation(
    payload: ConnectInstallationRequest,
    request: Request,
    tenant: AdminOrOwnerDep,
) -> InstallationResponse:
    return await GitHubService(
        tenant.session, request.app.state.settings
    ).connect_installation(tenant, payload)


@router.delete(
    "/orgs/{org_id}/github/installations/{installation_fk_id}",
    response_model=InstallationResponse,
)
async def disconnect_installation(
    installation_fk_id: UUID,
    request: Request,
    tenant: AdminOrOwnerDep,
) -> InstallationResponse:
    return await GitHubService(
        tenant.session, request.app.state.settings
    ).disconnect_installation(tenant, installation_fk_id)


@router.get(
    "/orgs/{org_id}/github/repositories",
    response_model=list[RepositoryResponse],
)
async def list_repositories(
    request: Request, tenant: TenantDep
) -> list[RepositoryResponse]:
    return await GitHubService(
        tenant.session, request.app.state.settings
    ).list_repositories(tenant)


@router.patch(
    "/orgs/{org_id}/github/repositories/{repo_uuid}",
    response_model=RepositoryResponse,
)
async def update_repository(
    repo_uuid: UUID,
    payload: UpdateRepositoryRequest,
    request: Request,
    tenant: ManagerPlusDep,
) -> RepositoryResponse:
    return await GitHubService(
        tenant.session, request.app.state.settings
    ).update_repository(tenant, repo_uuid, payload)


@router.get(
    "/orgs/{org_id}/github/projects/{project_id}/items",
    response_model=ProjectGitHubSummaryResponse,
)
async def get_project_github_summary(
    project_id: UUID,
    request: Request,
    tenant: TenantDep,
) -> ProjectGitHubSummaryResponse:
    return await GitHubService(
        tenant.session, request.app.state.settings
    ).get_project_summary(tenant, project_id)
