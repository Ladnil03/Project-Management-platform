from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import TenantContext
from app.core.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationAppError,
)
from app.modules.orgs.repository import OrgRepository
from app.modules.projects.models import Project
from app.modules.projects.repository import ProjectRepository
from app.modules.projects.schemas import (
    ActivityLogResponse,
    CreateProjectRequest,
    ProjectListResponse,
    ProjectMemberResponse,
    ProjectResponse,
    UpdateProjectRequest,
)


class ProjectService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = ProjectRepository(session)
        self.org_repo = OrgRepository(session)

    async def _require_project_access(
        self, tenant: TenantContext, project_id: UUID, require_manage: bool = False
    ) -> Project:
        project = await self.repo.get_project(tenant.org_id, project_id)
        if project is None:
            raise NotFoundError("PROJECT_NOT_FOUND", "Project not found.")

        is_admin = tenant.role in ("owner", "admin")
        is_member = await self.repo.is_project_member(
            tenant.org_id, project_id, tenant.membership_id
        )

        if require_manage:
            if not is_admin and not (tenant.role == "manager" and is_member):
                raise ForbiddenError("FORBIDDEN", "You cannot manage this project.")
        elif project.visibility == "private" and not is_admin and not is_member:
            raise ForbiddenError(
                "FORBIDDEN", "You do not have access to this private project."
            )
        return project

    async def create_project(
        self, tenant: TenantContext, payload: CreateProjectRequest
    ) -> ProjectResponse:
        if (
            payload.start_date is not None
            and payload.target_end_date is not None
            and payload.target_end_date < payload.start_date
        ):
            raise ValidationAppError(
                "INVALID_DATES", "Target end date cannot be before start date."
            )
        project = await self.repo.create_project(
            org_id=tenant.org_id,
            name=payload.name,
            description=payload.description,
            visibility=payload.visibility,
            start_date=payload.start_date,
            target_end_date=payload.target_end_date,
            created_by_id=tenant.user_id,
        )
        await self.repo.add_project_member(
            tenant.org_id, project.id, tenant.membership_id
        )
        await self.repo.add_activity(
            org_id=tenant.org_id,
            project_id=project.id,
            actor_user_id=tenant.user_id,
            action="project.created",
            entity_type="project",
            entity_id=project.id,
            details={"name": project.name, "visibility": project.visibility},
        )
        return ProjectResponse.model_validate(project)

    async def list_projects(
        self, tenant: TenantContext, limit: int, offset: int
    ) -> ProjectListResponse:
        include_private = tenant.role in ("owner", "admin")
        items, total = await self.repo.list_projects(
            tenant.org_id, tenant.membership_id, include_private, limit, offset
        )
        return ProjectListResponse(
            items=[ProjectResponse.model_validate(p) for p in items],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def get_project(
        self, tenant: TenantContext, project_id: UUID
    ) -> ProjectResponse:
        project = await self._require_project_access(tenant, project_id)
        return ProjectResponse.model_validate(project)

    async def update_project(
        self,
        tenant: TenantContext,
        project_id: UUID,
        payload: UpdateProjectRequest,
    ) -> ProjectResponse:
        project = await self._require_project_access(
            tenant, project_id, require_manage=True
        )
        if payload.name is not None:
            project.name = payload.name.strip()
        if payload.description is not None:
            project.description = payload.description.strip()
        if payload.status is not None:
            project.status = payload.status
        if payload.visibility is not None:
            project.visibility = payload.visibility
        if payload.start_date is not None:
            project.start_date = payload.start_date
        if payload.target_end_date is not None:
            project.target_end_date = payload.target_end_date

        if (
            project.start_date is not None
            and project.target_end_date is not None
            and project.target_end_date < project.start_date
        ):
            raise ValidationAppError(
                "INVALID_DATES", "Target end date cannot be before start date."
            )

        await self.repo.add_activity(
            org_id=tenant.org_id,
            project_id=project.id,
            actor_user_id=tenant.user_id,
            action="project.updated",
            entity_type="project",
            entity_id=project.id,
            details={"status": project.status, "visibility": project.visibility},
        )
        return ProjectResponse.model_validate(project)

    async def list_members(
        self, tenant: TenantContext, project_id: UUID
    ) -> list[ProjectMemberResponse]:
        await self._require_project_access(tenant, project_id)
        rows = await self.repo.list_project_members(tenant.org_id, project_id)
        return [
            ProjectMemberResponse(
                id=pm.id,
                membership_id=m.id,
                user_id=u.id,
                full_name=u.full_name,
                email=u.email,
                role=m.role,
            )
            for pm, m, u in rows
        ]

    async def add_member(
        self, tenant: TenantContext, project_id: UUID, membership_id: UUID
    ) -> ProjectMemberResponse:
        await self._require_project_access(tenant, project_id, require_manage=True)
        membership = await self.org_repo.get_membership(tenant.org_id, membership_id)
        if membership is None or not membership.is_active:
            raise NotFoundError(
                "MEMBER_NOT_FOUND", "Active organisation member not found."
            )
        existing = await self.repo.get_project_member(
            tenant.org_id, project_id, membership_id
        )
        if existing is not None:
            raise ConflictError(
                "ALREADY_PROJECT_MEMBER", "Member is already in this project."
            )

        pm = await self.repo.add_project_member(
            tenant.org_id, project_id, membership_id
        )
        await self.repo.add_activity(
            org_id=tenant.org_id,
            project_id=project_id,
            actor_user_id=tenant.user_id,
            action="project.member_added",
            entity_type="project_member",
            entity_id=pm.id,
            details={"membership_id": str(membership_id)},
        )
        rows = await self.repo.list_project_members(tenant.org_id, project_id)
        for item_pm, m, u in rows:
            if item_pm.id == pm.id:
                return ProjectMemberResponse(
                    id=item_pm.id,
                    membership_id=m.id,
                    user_id=u.id,
                    full_name=u.full_name,
                    email=u.email,
                    role=m.role,
                )
        raise NotFoundError("MEMBER_NOT_FOUND", "Member not found.")

    async def remove_member(
        self, tenant: TenantContext, project_id: UUID, membership_id: UUID
    ) -> None:
        await self._require_project_access(tenant, project_id, require_manage=True)
        pm = await self.repo.get_project_member(
            tenant.org_id, project_id, membership_id
        )
        if pm is None:
            raise NotFoundError("PROJECT_MEMBER_NOT_FOUND", "Project member not found.")
        await self.session.delete(pm)
        await self.repo.add_activity(
            org_id=tenant.org_id,
            project_id=project_id,
            actor_user_id=tenant.user_id,
            action="project.member_removed",
            entity_type="project_member",
            entity_id=pm.id,
            details={"membership_id": str(membership_id)},
        )

    async def list_activity(
        self, tenant: TenantContext, project_id: UUID, limit: int, offset: int
    ) -> list[ActivityLogResponse]:
        await self._require_project_access(tenant, project_id)
        rows = await self.repo.list_activity(tenant.org_id, project_id, limit, offset)
        return [ActivityLogResponse.model_validate(r) for r in rows]
