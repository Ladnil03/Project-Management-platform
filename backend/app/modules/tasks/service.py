from collections import defaultdict, deque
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
from app.modules.projects.repository import ProjectRepository
from app.modules.projects.service import ProjectService
from app.modules.tasks.models import Task
from app.modules.tasks.repository import TaskRepository
from app.modules.tasks.schemas import (
    AssigneeSummary,
    CreateTaskRequest,
    TaskListResponse,
    TaskResponse,
    UpdateTaskRequest,
)


def _has_path(edges: list[tuple[UUID, UUID]], start: UUID, target: UUID) -> bool:
    adj: dict[UUID, list[UUID]] = defaultdict(list)
    for src, dst in edges:
        adj[src].append(dst)
    visited: set[UUID] = {start}
    queue: deque[UUID] = deque([start])
    while queue:
        node = queue.popleft()
        if node == target:
            return True
        for nxt in adj.get(node, []):
            if nxt not in visited:
                visited.add(nxt)
                queue.append(nxt)
    return False


class TaskService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = TaskRepository(session)
        self.project_repo = ProjectRepository(session)
        self.project_service = ProjectService(session)
        self.org_repo = OrgRepository(session)

    async def _hydrate_tasks(
        self, org_id: UUID, project_id: UUID, tasks: list[Task]
    ) -> list[TaskResponse]:
        if not tasks:
            return []
        task_ids = [t.id for t in tasks]
        assign_rows = await self.repo.list_assignments_for_tasks(org_id, task_ids)
        deps = await self.repo.list_dependencies_for_project(org_id, project_id)

        assignees_map: dict[UUID, list[AssigneeSummary]] = defaultdict(list)
        for assignment, membership, user in assign_rows:
            assignees_map[assignment.task_id].append(
                AssigneeSummary(
                    membership_id=membership.id,
                    user_id=user.id,
                    full_name=user.full_name,
                    email=user.email,
                )
            )

        preds_map: dict[UUID, list[UUID]] = defaultdict(list)
        task_id_set = set(task_ids)
        for dep in deps:
            if dep.successor_id in task_id_set:
                preds_map[dep.successor_id].append(dep.predecessor_id)

        return [
            TaskResponse(
                id=t.id,
                org_id=t.org_id,
                project_id=t.project_id,
                title=t.title,
                description=t.description,
                status=t.status,
                priority=t.priority,
                estimated_hours=t.estimated_hours,
                actual_hours=t.actual_hours,
                due_date=t.due_date,
                is_pinned=t.is_pinned,
                pinned_start=t.pinned_start,
                position=t.position,
                created_by_id=t.created_by_id,
                created_at=t.created_at,
                assignees=assignees_map[t.id],
                predecessor_ids=preds_map[t.id],
            )
            for t in tasks
        ]

    async def create_task(
        self, tenant: TenantContext, project_id: UUID, payload: CreateTaskRequest
    ) -> TaskResponse:
        await self.project_service._require_project_access(
            tenant, project_id, require_manage=True
        )
        task = await self.repo.create_task(
            org_id=tenant.org_id,
            project_id=project_id,
            title=payload.title,
            description=payload.description,
            status=payload.status,
            priority=payload.priority,
            estimated_hours=payload.estimated_hours,
            due_date=payload.due_date,
            position=payload.position,
            created_by_id=tenant.user_id,
        )
        await self.project_repo.add_activity(
            org_id=tenant.org_id,
            project_id=project_id,
            actor_user_id=tenant.user_id,
            action="task.created",
            entity_type="task",
            entity_id=task.id,
            details={"title": task.title, "priority": task.priority},
        )
        return (await self._hydrate_tasks(tenant.org_id, project_id, [task]))[0]

    async def list_tasks(
        self,
        tenant: TenantContext,
        project_id: UUID,
        status: str | None,
        priority: str | None,
        limit: int,
        offset: int,
    ) -> TaskListResponse:
        await self.project_service._require_project_access(tenant, project_id)
        tasks, total = await self.repo.list_tasks(
            tenant.org_id, project_id, status, priority, limit, offset
        )
        hydrated = await self._hydrate_tasks(tenant.org_id, project_id, tasks)
        return TaskListResponse(items=hydrated, total=total, limit=limit, offset=offset)

    async def get_task(self, tenant: TenantContext, task_id: UUID) -> TaskResponse:
        task = await self.repo.get_task(tenant.org_id, task_id)
        if task is None:
            raise NotFoundError("TASK_NOT_FOUND", "Task not found.")
        await self.project_service._require_project_access(tenant, task.project_id)
        return (await self._hydrate_tasks(tenant.org_id, task.project_id, [task]))[0]

    async def update_task(
        self, tenant: TenantContext, task_id: UUID, payload: UpdateTaskRequest
    ) -> TaskResponse:
        task = await self.repo.get_task(tenant.org_id, task_id)
        if task is None:
            raise NotFoundError("TASK_NOT_FOUND", "Task not found.")

        if tenant.role == "member":
            await self.project_service._require_project_access(tenant, task.project_id)
            assigned = await self.repo.get_assignment(
                tenant.org_id, task.id, tenant.membership_id
            )
            if assigned is None:
                raise ForbiddenError(
                    "FORBIDDEN",
                    "Members can only update status of tasks assigned to them.",
                )
            non_status_fields = (
                payload.title,
                payload.description,
                payload.priority,
                payload.estimated_hours,
                payload.due_date,
                payload.position,
            )
            if any(v is not None for v in non_status_fields):
                raise ForbiddenError(
                    "FORBIDDEN", "Members can only update task status."
                )
        else:
            await self.project_service._require_project_access(
                tenant, task.project_id, require_manage=True
            )

        if payload.title is not None:
            task.title = payload.title.strip()
        if payload.description is not None:
            task.description = payload.description.strip()
        if payload.status is not None:
            task.status = payload.status
        if payload.priority is not None:
            task.priority = payload.priority
        if payload.estimated_hours is not None:
            task.estimated_hours = payload.estimated_hours
        if payload.actual_hours is not None:
            task.actual_hours = payload.actual_hours
        if payload.due_date is not None:
            task.due_date = payload.due_date
        if payload.is_pinned is not None:
            task.is_pinned = payload.is_pinned
        if payload.pinned_start is not None:
            task.pinned_start = payload.pinned_start
        if payload.position is not None:
            task.position = payload.position

        await self.project_repo.add_activity(
            org_id=tenant.org_id,
            project_id=task.project_id,
            actor_user_id=tenant.user_id,
            action="task.updated",
            entity_type="task",
            entity_id=task.id,
            details={"status": task.status, "priority": task.priority},
        )
        return (await self._hydrate_tasks(tenant.org_id, task.project_id, [task]))[0]

    async def delete_task(self, tenant: TenantContext, task_id: UUID) -> None:
        task = await self.repo.get_task(tenant.org_id, task_id)
        if task is None:
            raise NotFoundError("TASK_NOT_FOUND", "Task not found.")
        await self.project_service._require_project_access(
            tenant, task.project_id, require_manage=True
        )
        await self.session.delete(task)
        await self.project_repo.add_activity(
            org_id=tenant.org_id,
            project_id=task.project_id,
            actor_user_id=tenant.user_id,
            action="task.deleted",
            entity_type="task",
            entity_id=task.id,
            details={"title": task.title},
        )

    async def add_dependency(
        self, tenant: TenantContext, task_id: UUID, predecessor_id: UUID
    ) -> TaskResponse:
        if task_id == predecessor_id:
            raise ValidationAppError(
                "SELF_DEPENDENCY", "A task cannot depend on itself."
            )
        successor = await self.repo.get_task(tenant.org_id, task_id)
        predecessor = await self.repo.get_task(tenant.org_id, predecessor_id)
        if successor is None or predecessor is None:
            raise NotFoundError("TASK_NOT_FOUND", "Task not found.")
        if successor.project_id != predecessor.project_id:
            raise ValidationAppError(
                "CROSS_PROJECT_DEPENDENCY",
                "Dependencies must be within the same project.",
            )
        await self.project_service._require_project_access(
            tenant, successor.project_id, require_manage=True
        )
        existing = await self.repo.get_dependency(
            tenant.org_id, predecessor_id, task_id
        )
        if existing is not None:
            raise ConflictError("DEPENDENCY_EXISTS", "Dependency already exists.")

        deps = await self.repo.list_dependencies_for_project(
            tenant.org_id, successor.project_id
        )
        edges = [(d.predecessor_id, d.successor_id) for d in deps]
        if _has_path(edges, task_id, predecessor_id):
            raise ValidationAppError(
                "DEPENDENCY_CYCLE",
                "Adding this dependency would create a cycle.",
            )

        await self.repo.add_dependency(
            tenant.org_id, successor.project_id, predecessor_id, task_id
        )
        await self.project_repo.add_activity(
            org_id=tenant.org_id,
            project_id=successor.project_id,
            actor_user_id=tenant.user_id,
            action="task.dependency_added",
            entity_type="task",
            entity_id=successor.id,
            details={"predecessor_id": str(predecessor_id)},
        )
        return (
            await self._hydrate_tasks(tenant.org_id, successor.project_id, [successor])
        )[0]

    async def remove_dependency(
        self, tenant: TenantContext, task_id: UUID, predecessor_id: UUID
    ) -> None:
        task = await self.repo.get_task(tenant.org_id, task_id)
        if task is None:
            raise NotFoundError("TASK_NOT_FOUND", "Task not found.")
        await self.project_service._require_project_access(
            tenant, task.project_id, require_manage=True
        )
        dep = await self.repo.get_dependency(tenant.org_id, predecessor_id, task_id)
        if dep is None:
            raise NotFoundError("DEPENDENCY_NOT_FOUND", "Dependency not found.")
        await self.session.delete(dep)

    async def assign_task(
        self, tenant: TenantContext, task_id: UUID, membership_id: UUID
    ) -> TaskResponse:
        task = await self.repo.get_task(tenant.org_id, task_id)
        if task is None:
            raise NotFoundError("TASK_NOT_FOUND", "Task not found.")
        project = await self.project_service._require_project_access(
            tenant, task.project_id, require_manage=True
        )
        membership = await self.org_repo.get_membership(tenant.org_id, membership_id)
        if membership is None or not membership.is_active:
            raise NotFoundError(
                "MEMBER_NOT_FOUND", "Active organisation member not found."
            )
        if project.visibility == "private":
            is_pm = await self.project_repo.is_project_member(
                tenant.org_id, project.id, membership_id
            )
            if not is_pm and membership.role not in ("owner", "admin"):
                raise ValidationAppError(
                    "NOT_PROJECT_MEMBER",
                    "Add member to this private project before assigning tasks.",
                )
        existing = await self.repo.get_assignment(tenant.org_id, task.id, membership_id)
        if existing is not None:
            raise ConflictError(
                "ALREADY_ASSIGNED", "Member is already assigned to this task."
            )

        await self.repo.add_assignment(
            tenant.org_id, task.project_id, task.id, membership_id, tenant.user_id
        )
        await self.project_repo.add_activity(
            org_id=tenant.org_id,
            project_id=task.project_id,
            actor_user_id=tenant.user_id,
            action="task.assigned",
            entity_type="task",
            entity_id=task.id,
            details={"membership_id": str(membership_id), "source": "manual"},
        )
        return (await self._hydrate_tasks(tenant.org_id, task.project_id, [task]))[0]

    async def unassign_task(
        self, tenant: TenantContext, task_id: UUID, membership_id: UUID
    ) -> None:
        task = await self.repo.get_task(tenant.org_id, task_id)
        if task is None:
            raise NotFoundError("TASK_NOT_FOUND", "Task not found.")
        await self.project_service._require_project_access(
            tenant, task.project_id, require_manage=True
        )
        existing = await self.repo.get_assignment(tenant.org_id, task.id, membership_id)
        if existing is None:
            raise NotFoundError("ASSIGNMENT_NOT_FOUND", "Assignment not found.")
        await self.session.delete(existing)
        await self.project_repo.add_activity(
            org_id=tenant.org_id,
            project_id=task.project_id,
            actor_user_id=tenant.user_id,
            action="task.unassigned",
            entity_type="task",
            entity_id=task.id,
            details={"membership_id": str(membership_id)},
        )
