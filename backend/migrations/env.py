import asyncio

from alembic import context
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import DbSettings


def migrate(connection: Connection) -> None:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()


async def run() -> None:
    db_settings = DbSettings()
    url = str(db_settings.database_url).replace("-pooler.", ".")
    engine = create_async_engine(
        url, connect_args=db_settings.db_connect_args
    )
    try:
        async with engine.connect() as conn:
            await conn.run_sync(migrate)
    finally:
        await engine.dispose()


asyncio.run(run())
