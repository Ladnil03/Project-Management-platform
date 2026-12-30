from datetime import date
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import User
from app.modules.orgs.models import Membership
from app.modules.projects.models import ActivityLog, Project, ProjectMember


class ProjectRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_project(
        self,
        org_id: UUID,
        name: str,
        description: str,
        visibility: str,
        start_date: date | None,
        target_end_date: date | None,
        created_by_id: UUID,
    ) -> Project:
        project = Project(
            org_id=org_id,
            name=name.strip(),
            description=description.strip(),
            visibility=visibility,
            start_date=start_date,
            target_end_date=target_end_date,
            created_by_id=created_by_id,
        )
        self.session.add(project)
        await self.session.flush()
        return project

    async def lock_project(self, org_id: UUID, project_id: UUID) -> None:
        # Serialize operations that read and then change a project-wide invariant.
        await self.session.execute(
            select(Project.id)
            .where(Project.org_id == org_id, Project.id == project_id)
            .with_for_update()
        )

    async def get_project(self, org_id: UUID, project_id: UUID) -> Project | None:
        result = await self.session.execute(
            select(Project).where(Project.org_id == org_id, Project.id == project_id)
        )
        return result.scalar_one_or_none()

    async def list_projects(
        self,
        org_id: UUID,
        membership_id: UUID,
        include_private: bool,
        limit: int,
        offset: int,
    ) -> tuple[list[Project], int]:
        base = select(Project).where(Project.org_id == org_id)
        if not include_private:
            member_subq = select(ProjectMember.project_id).where(
                ProjectMember.org_id == org_id,
                ProjectMember.membership_id == membership_id,
            )
            base = base.where(
                or_(Project.visibility == "org", Project.id.in_(member_subq))
            )

        total_result = await self.session.execute(
            select(func.count()).select_from(base.subquery())
        )
        total = int(total_result.scalar_one())

        rows_result = await self.session.execute(
            base.order_by(Project.created_at.desc()).limit(limit).offset(offset)
        )
        return list(rows_result.scalars().all()), total

    async def is_project_member(
        self, org_id: UUID, project_id: UUID, membership_id: UUID
    ) -> bool:
        result = await self.session.execute(
            select(ProjectMember.id).where(
                ProjectMember.org_id == org_id,
                ProjectMember.project_id == project_id,
                ProjectMember.membership_id == membership_id,
            )
        )
        return result.scalar_one_or_none() is not None

    async def add_project_member(
        self, org_id: UUID, project_id: UUID, membership_id: UUID
    ) -> ProjectMember:
        pm = ProjectMember(
            org_id=org_id, project_id=project_id, membership_id=membership_id
        )
        self.session.add(pm)
        await self.session.flush()
        return pm

    async def get_project_member(
        self, org_id: UUID, project_id: UUID, membership_id: UUID
    ) -> ProjectMember | None:
        result = await self.session.execute(
            select(ProjectMember).where(
                ProjectMember.org_id == org_id,
                ProjectMember.project_id == project_id,
                ProjectMember.membership_id == membership_id,
            )
        )
        return result.scalar_one_or_none()

    async def list_project_members(
        self, org_id: UUID, project_id: UUID
    ) -> list[tuple[ProjectMember, Membership, User]]:
        result = await self.session.execute(
            select(ProjectMember, Membership, User)
            .join(Membership, Membership.id == ProjectMember.membership_id)
            .join(User, User.id == Membership.user_id)
            .where(
                ProjectMember.org_id == org_id,
                ProjectMember.project_id == project_id,
            )
            .order_by(User.full_name.asc())
        )
        return list(result.tuples().all())

    async def add_activity(
        self,
        org_id: UUID,
        project_id: UUID,
        actor_user_id: UUID,
        action: str,
        entity_type: str,
        entity_id: UUID,
        details: dict[str, object] | None = None,
    ) -> None:
        self.session.add(
            ActivityLog(
                org_id=org_id,
                project_id=project_id,
                actor_user_id=actor_user_id,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                details=details or {},
            )
        )

    async def list_activity(
        self, org_id: UUID, project_id: UUID, limit: int, offset: int
    ) -> list[ActivityLog]:
        result = await self.session.execute(
            select(ActivityLog)
            .where(
                ActivityLog.org_id == org_id,
                ActivityLog.project_id == project_id,
            )
            .order_by(ActivityLog.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())
