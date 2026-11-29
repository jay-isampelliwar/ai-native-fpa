"""The Postgres checkpointer that keeps each conversation's graph state across restarts and deploys."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from app.core.config import get_settings
from app.db.session import database_url


CHECKPOINT_TABLES = frozenset({
    "checkpoints",
    "checkpoint_blobs",
    "checkpoint_writes",
    "checkpoint_migrations",
    })

POOL_MAX_SIZE = 10
POOL_MAX_IDLE_SECONDS = 240


def checkpointer_url() -> str:

    """Return the database URL in plain libpq form, since psycopg does not read the SQLAlchemy driver prefix."""

    return database_url().replace("postgresql+psycopg://", "postgresql://", 1)


@asynccontextmanager
async def open_checkpointer() -> AsyncGenerator[AsyncPostgresSaver, None]:

    """Open a pool that checks each connection before lending it, create the checkpoint tables if missing, and close the pool on exit."""

    pool = AsyncConnectionPool(
        checkpointer_url(),
        max_size=POOL_MAX_SIZE,
        max_idle=POOL_MAX_IDLE_SECONDS,
        check=AsyncConnectionPool.check_connection,
        open=False,
        kwargs={
            "autocommit": True,
            "prepare_threshold": None,
            "row_factory": dict_row,
            "connect_timeout": get_settings().DB_CONNECT_TIMEOUT_SECONDS,
            },
        )

    await pool.open()

    try:

        checkpointer = AsyncPostgresSaver(pool)

        await checkpointer.setup()

        yield checkpointer

    finally:

        await pool.close()
