from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.core.deps import TenantContext, TenantDep, require_roles
from app.modules.tasks.schemas import (
    AddDependencyRequest,
    AssignTaskRequest,
    CreateTaskRequest,
    TaskListResponse,
    TaskPriority,
    TaskResponse,
    TaskStatus,
    UpdateTaskRequest,
)
from app.modules.tasks.service import TaskService

router = APIRouter(prefix="/api/v1/orgs/{org_id}", tags=["tasks"])

ManagerPlusDep = Annotated[
    TenantContext, Depends(require_roles("owner", "admin", "manager"))
]


@router.post(
    "/projects/{project_id}/tasks", response_model=TaskResponse, status_code=201
)
async def create_task(
    project_id: UUID,
    payload: CreateTaskRequest,
    tenant: ManagerPlusDep,
) -> TaskResponse:
    return await TaskService(tenant.session).create_task(tenant, project_id, payload)


@router.get("/projects/{project_id}/tasks", response_model=TaskListResponse)
async def list_tasks(
    project_id: UUID,
    tenant: TenantDep,
    status: TaskStatus | None = None,
    priority: TaskPriority | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> TaskListResponse:
    return await TaskService(tenant.session).list_tasks(
        tenant, project_id, status, priority, limit, offset
    )


@router.get("/tasks/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: UUID,
    tenant: TenantDep,
) -> TaskResponse:
    return await TaskService(tenant.session).get_task(tenant, task_id)


@router.patch("/tasks/{task_id}", response_model=TaskResponse)
async def update_task(
    task_id: UUID,
    payload: UpdateTaskRequest,
    tenant: TenantDep,
) -> TaskResponse:
    return await TaskService(tenant.session).update_task(tenant, task_id, payload)


@router.delete("/tasks/{task_id}", status_code=204)
async def delete_task(
    task_id: UUID,
    tenant: ManagerPlusDep,
) -> None:
    await TaskService(tenant.session).delete_task(tenant, task_id)


@router.post("/tasks/{task_id}/dependencies", response_model=TaskResponse)
async def add_dependency(
    task_id: UUID,
    payload: AddDependencyRequest,
    tenant: ManagerPlusDep,
) -> TaskResponse:
    return await TaskService(tenant.session).add_dependency(
        tenant, task_id, payload.predecessor_id
    )


@router.delete("/tasks/{task_id}/dependencies/{predecessor_id}", status_code=204)
async def remove_dependency(
    task_id: UUID,
    predecessor_id: UUID,
    tenant: ManagerPlusDep,
) -> None:
    await TaskService(tenant.session).remove_dependency(tenant, task_id, predecessor_id)


@router.post("/tasks/{task_id}/assignments", response_model=TaskResponse)
async def assign_task(
    task_id: UUID,
    payload: AssignTaskRequest,
    tenant: ManagerPlusDep,
) -> TaskResponse:
    return await TaskService(tenant.session).assign_task(
        tenant, task_id, payload.membership_id
    )


@router.delete("/tasks/{task_id}/assignments/{membership_id}", status_code=204)
async def unassign_task(
    task_id: UUID,
    membership_id: UUID,
    tenant: ManagerPlusDep,
) -> None:
    await TaskService(tenant.session).unassign_task(tenant, task_id, membership_id)
