from datetime import datetime
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.github.models import (
    GitHubEvent,
    GitHubInstallation,
    GitHubItem,
    GitHubRepository,
)
from app.modules.projects.models import Project, ProjectMember


class GitHubRepositoryStore:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_installation_by_external_id(
        self, installation_id: int
    ) -> GitHubInstallation | None:
        result = await self.session.execute(
            select(GitHubInstallation)
            .where(GitHubInstallation.installation_id == installation_id)
            .with_for_update()
        )
        return result.scalar_one_or_none()

    async def get_installation(
        self, org_id: UUID, id_: UUID
    ) -> GitHubInstallation | None:
        result = await self.session.execute(
            select(GitHubInstallation).where(
                GitHubInstallation.org_id == org_id, GitHubInstallation.id == id_
            )
        )
        return result.scalar_one_or_none()

    async def list_installations(self, org_id: UUID) -> list[GitHubInstallation]:
        result = await self.session.execute(
            select(GitHubInstallation)
            .where(GitHubInstallation.org_id == org_id)
            .order_by(GitHubInstallation.created_at.desc())
        )
        return list(result.scalars().all())

    async def upsert_repo(
        self,
        org_id: UUID,
        installation_fk_id: UUID,
        repo_id: int,
        full_name: str,
        suggested_skills: list[str] | None = None,
    ) -> GitHubRepository:
        result = await self.session.execute(
            select(GitHubRepository).where(
                GitHubRepository.org_id == org_id, GitHubRepository.repo_id == repo_id
            )
        )
        repo = result.scalar_one_or_none()
        if repo is None:
            repo = GitHubRepository(
                org_id=org_id,
                installation_fk_id=installation_fk_id,
                repo_id=repo_id,
                full_name=full_name,
                suggested_skills=suggested_skills or [],
            )
            self.session.add(repo)
            await self.session.flush()
        else:
            repo.full_name = full_name
            if suggested_skills:
                merged = sorted(set(repo.suggested_skills) | set(suggested_skills))
                repo.suggested_skills = merged
        return repo

    async def list_repos(
        self, org_id: UUID, membership_id: UUID | None
    ) -> list[GitHubRepository]:
        stmt = select(GitHubRepository).where(GitHubRepository.org_id == org_id)
        if membership_id is not None:
            private_projects = select(ProjectMember.project_id).where(
                ProjectMember.org_id == org_id,
                ProjectMember.membership_id == membership_id,
            )
            visible = select(Project.id).where(
                Project.org_id == org_id,
                or_(Project.visibility == "org", Project.id.in_(private_projects)),
            )
            stmt = stmt.where(
                GitHubRepository.project_id.in_(visible),
                GitHubRepository.is_selected.is_(True),
            )
        result = await self.session.execute(
            stmt.order_by(GitHubRepository.full_name.asc())
        )
        return list(result.scalars().all())

    async def get_repo(self, org_id: UUID, repo_uuid: UUID) -> GitHubRepository | None:
        result = await self.session.execute(
            select(GitHubRepository).where(
                GitHubRepository.org_id == org_id, GitHubRepository.id == repo_uuid
            )
        )
        return result.scalar_one_or_none()

    async def get_event_by_delivery(
        self, org_id: UUID, delivery_id: str
    ) -> GitHubEvent | None:
        result = await self.session.execute(
            select(GitHubEvent).where(
                GitHubEvent.org_id == org_id,
                GitHubEvent.delivery_id == delivery_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_item(
        self,
        org_id: UUID,
        repository_id: UUID,
        item_type: str,
        external_id: int,
    ) -> GitHubItem | None:
        result = await self.session.execute(
            select(GitHubItem).where(
                GitHubItem.org_id == org_id,
                GitHubItem.repository_id == repository_id,
                GitHubItem.item_type == item_type,
                GitHubItem.external_id == external_id,
            )
        )
        return result.scalar_one_or_none()

    async def list_project_items(
        self, org_id: UUID, project_id: UUID
    ) -> tuple[list[GitHubItem], list[GitHubRepository]]:
        repos_res = await self.session.execute(
            select(GitHubRepository).where(
                GitHubRepository.org_id == org_id,
                GitHubRepository.project_id == project_id,
                GitHubRepository.is_selected.is_(True),
            )
        )
        repos = list(repos_res.scalars().all())
        if not repos:
            return [], []
        repo_ids = [r.id for r in repos]
        items_res = await self.session.execute(
            select(GitHubItem)
            .where(GitHubItem.org_id == org_id, GitHubItem.repository_id.in_(repo_ids))
            .order_by(GitHubItem.external_updated_at.desc())
        )
        return list(items_res.scalars().all()), repos

    async def upsert_item(
        self,
        org_id: UUID,
        repository_id: UUID,
        item_type: str,
        external_id: int,
        number: int,
        title: str,
        state: str,
        opened_at: datetime,
        closed_at: datetime | None,
        cycle_time_hours: float | None,
        external_updated_at: datetime,
    ) -> GitHubItem | None:
        existing = await self.get_item(org_id, repository_id, item_type, external_id)
        if existing is not None:
            # Out-of-order protection: ignore stale events
            if external_updated_at < existing.external_updated_at:
                return None
            existing.title = title[:300]
            existing.state = state
            existing.closed_at = closed_at
            existing.cycle_time_hours = cycle_time_hours
            existing.external_updated_at = external_updated_at
            return existing
        item = GitHubItem(
            org_id=org_id,
            repository_id=repository_id,
            item_type=item_type,
            external_id=external_id,
            number=number,
            title=title[:300],
            state=state,
            opened_at=opened_at,
            closed_at=closed_at,
            cycle_time_hours=cycle_time_hours,
            external_updated_at=external_updated_at,
        )
        self.session.add(item)
        await self.session.flush()
        return item
