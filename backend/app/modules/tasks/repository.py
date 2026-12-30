from datetime import date
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import User
from app.modules.orgs.models import Membership
from app.modules.tasks.models import Assignment, Task, TaskDependency


class TaskRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_task(
        self,
        org_id: UUID,
        project_id: UUID,
        title: str,
        description: str,
        status: str,
        priority: str,
        estimated_hours: float,
        due_date: date | None,
        position: int,
        created_by_id: UUID,
    ) -> Task:
        task = Task(
            org_id=org_id,
            project_id=project_id,
            title=title.strip(),
            description=description.strip(),
            status=status,
            priority=priority,
            estimated_hours=estimated_hours,
            due_date=due_date,
            position=position,
            created_by_id=created_by_id,
        )
        self.session.add(task)
        await self.session.flush()
        return task

    async def get_task(self, org_id: UUID, task_id: UUID) -> Task | None:
        result = await self.session.execute(
            select(Task).where(Task.org_id == org_id, Task.id == task_id)
        )
        return result.scalar_one_or_none()

    async def list_tasks(
        self,
        org_id: UUID,
        project_id: UUID,
        status: str | None,
        priority: str | None,
        limit: int,
        offset: int,
    ) -> tuple[list[Task], int]:
        base = select(Task).where(Task.org_id == org_id, Task.project_id == project_id)
        if status is not None:
            base = base.where(Task.status == status)
        if priority is not None:
            base = base.where(Task.priority == priority)

        total_result = await self.session.execute(
            select(func.count()).select_from(base.subquery())
        )
        total = int(total_result.scalar_one())

        rows = await self.session.execute(
            base.order_by(Task.position.asc(), Task.created_at.asc())
            .limit(limit)
            .offset(offset)
        )
        return list(rows.scalars().all()), total

    async def list_assignments_for_tasks(
        self, org_id: UUID, task_ids: list[UUID]
    ) -> list[tuple[Assignment, Membership, User]]:
        if not task_ids:
            return []
        result = await self.session.execute(
            select(Assignment, Membership, User)
            .join(Membership, Membership.id == Assignment.membership_id)
            .join(User, User.id == Membership.user_id)
            .where(Assignment.org_id == org_id, Assignment.task_id.in_(task_ids))
        )
        return list(result.tuples().all())

    async def list_dependencies_for_project(
        self, org_id: UUID, project_id: UUID
    ) -> list[TaskDependency]:
        result = await self.session.execute(
            select(TaskDependency).where(
                TaskDependency.org_id == org_id,
                TaskDependency.project_id == project_id,
            )
        )
        return list(result.scalars().all())

    async def get_dependency(
        self, org_id: UUID, predecessor_id: UUID, successor_id: UUID
    ) -> TaskDependency | None:
        result = await self.session.execute(
            select(TaskDependency).where(
                TaskDependency.org_id == org_id,
                TaskDependency.predecessor_id == predecessor_id,
                TaskDependency.successor_id == successor_id,
            )
        )
        return result.scalar_one_or_none()

    async def add_dependency(
        self, org_id: UUID, project_id: UUID, predecessor_id: UUID, successor_id: UUID
    ) -> TaskDependency:
        dep = TaskDependency(
            org_id=org_id,
            project_id=project_id,
            predecessor_id=predecessor_id,
            successor_id=successor_id,
        )
        self.session.add(dep)
        await self.session.flush()
        return dep

    async def get_assignment(
        self, org_id: UUID, task_id: UUID, membership_id: UUID
    ) -> Assignment | None:
        result = await self.session.execute(
            select(Assignment).where(
                Assignment.org_id == org_id,
                Assignment.task_id == task_id,
                Assignment.membership_id == membership_id,
            )
        )
        return result.scalar_one_or_none()

    async def add_assignment(
        self,
        org_id: UUID,
        project_id: UUID,
        task_id: UUID,
        membership_id: UUID,
        assigned_by_id: UUID,
    ) -> Assignment:
        assignment = Assignment(
            org_id=org_id,
            project_id=project_id,
            task_id=task_id,
            membership_id=membership_id,
            assigned_by_id=assigned_by_id,
            source="manual",
        )
        self.session.add(assignment)
        await self.session.flush()
        return assignment
