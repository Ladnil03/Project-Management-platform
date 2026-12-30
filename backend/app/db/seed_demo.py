"""Idempotent demo organisation seeder (clearly labelled sample data).

Usage:
    uv run python -m app.db.seed_demo
"""

import asyncio
import os
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings
from app.core.security import hash_password
from app.db.session import create_session_factory, set_tenant_context
from app.modules.auth.models import User
from app.modules.orgs.models import Membership, Organisation
from app.modules.projects.models import Project, ProjectMember
from app.modules.tasks.models import Assignment, Task


async def seed() -> None:
    password = os.environ.get("DEMO_PASSWORD", "")
    if not 12 <= len(password) <= 128:
        raise ValueError("Set a unique DEMO_PASSWORD between 12 and 128 characters.")
    settings = Settings()
    engine = create_async_engine(
        settings.database_url, connect_args=settings.db_connect_args
    )
    factory = create_session_factory(engine)
    try:
        async with factory() as session, session.begin():
            existing_user = (
                await session.execute(
                    select(User).where(User.email == "demo@example.com")
                )
            ).scalar_one_or_none()
            if existing_user is not None:
                print("Demo data already seeded.")
                return

            owner = User(
                email="demo@example.com",
                password_hash=hash_password(password),
                full_name="Demo Manager (Sample)",
            )
            session.add(owner)
            await session.flush()

            org = Organisation(
                name="Demo Engineering Team (Sample Data)",
                slug="demo-engineering-sample",
            )
            session.add(org)
            await session.flush()

            await set_tenant_context(session, org.id)
            membership = Membership(org_id=org.id, user_id=owner.id, role="owner")
            session.add(membership)
            await session.flush()

            project = Project(
                org_id=org.id,
                name="[Sample] Customer Portal v2",
                description="Clearly labelled sample project for exploring AI breakdown, allocation, and scheduling.",
                visibility="org",
                created_by_id=owner.id,
            )
            session.add(project)
            await session.flush()
            session.add(
                ProjectMember(
                    org_id=org.id,
                    project_id=project.id,
                    membership_id=membership.id,
                )
            )

            t1 = Task(
                org_id=org.id,
                project_id=project.id,
                title="[Sample] Design PostgreSQL RLS schema",
                estimated_hours=4.0,
                priority="high",
                due_date=date.today() + timedelta(days=3),
                created_by_id=owner.id,
            )
            session.add(t1)
            await session.flush()
            session.add(
                Assignment(
                    org_id=org.id,
                    project_id=project.id,
                    task_id=t1.id,
                    membership_id=membership.id,
                    assigned_by_id=owner.id,
                    source="manual",
                )
            )
            print("Seeded demo@example.com")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())
