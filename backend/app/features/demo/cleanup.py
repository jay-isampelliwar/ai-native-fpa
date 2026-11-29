"""The demo cleanup worker: a slow loop that deletes demo users older than DEMO_KEEP_DAYS with every row and file they own."""

import asyncio
import logging
from contextlib import suppress
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.enums import RunStatus
from app.db.models import (
    AgentRun,
    Assumption,
    BankAccount,
    Conversation,
    CreditCard,
    DataCoverage,
    Document,
    DocumentChunk,
    DocumentFact,
    Expense,
    FamilyMember,
    FixedDeposit,
    Goal,
    GoalAllocation,
    Holding,
    ImportRow,
    IncomeSource,
    InsurancePolicy,
    Loan,
    MemoryEvent,
    MemoryItem,
    Message,
    OutboxEvent,
    PhysicalAsset,
    RetirementAccount,
    SipPlan,
    TaxProfile,
    ToolApproval,
    ToolCall,
    ToolOperation,
    Transaction,
    User,
    )
from app.db.session import SessionLocal, engine
from app.features.documents.storage import delete_file


log = logging.getLogger(__name__)

BY_USER = "user"
BY_CONVERSATION = "conversation"

DELETE_ORDER = (
    (MemoryEvent, BY_USER),
    (MemoryItem, BY_USER),
    (OutboxEvent, BY_USER),
    (ToolApproval, BY_USER),
    (ToolOperation, BY_USER),
    (ToolCall, BY_CONVERSATION),
    (Message, BY_CONVERSATION),
    (AgentRun, BY_CONVERSATION),
    (Conversation, BY_USER),
    (GoalAllocation, BY_USER),
    (Goal, BY_USER),
    (SipPlan, BY_USER),
    (Holding, BY_USER),
    (Loan, BY_USER),
    (PhysicalAsset, BY_USER),
    (InsurancePolicy, BY_USER),
    (FamilyMember, BY_USER),
    (BankAccount, BY_USER),
    (FixedDeposit, BY_USER),
    (RetirementAccount, BY_USER),
    (IncomeSource, BY_USER),
    (Expense, BY_USER),
    (Transaction, BY_USER),
    (CreditCard, BY_USER),
    (Assumption, BY_USER),
    (TaxProfile, BY_USER),
    (DataCoverage, BY_USER),
    (ImportRow, BY_USER),
    (DocumentChunk, BY_USER),
    (DocumentFact, BY_USER),
    (Document, BY_USER),
    )

BUSY_RUN_STATUSES = (RunStatus.queued, RunStatus.running, RunStatus.cancel_requested)


async def expired_demo_users(
    session: AsyncSession,
    cutoff: datetime,
    limit: int,
    ) -> list[int]:

    """Ids of demo users made before cutoff with no reply being written right now, oldest first."""

    busy = (
        select(AgentRun.id)
        .join(Conversation, Conversation.id == AgentRun.conversation_id)
        .where(Conversation.user_id == User.id, AgentRun.status.in_(BUSY_RUN_STATUSES))
        )

    query = (
        select(User.id)
        .where(User.is_demo, User.created_at < cutoff, ~busy.exists())
        .order_by(User.created_at)
        .limit(limit)
        )

    return list(await session.scalars(query))


async def delete_user(session: AsyncSession, user_id: int) -> list[str]:

    """Delete the user and every row they own in one commit, children before parents, and return the paths of their saved files."""

    paths = list(await session.scalars(select(Document.storage_path).where(Document.user_id == user_id)))

    conversation_ids = select(Conversation.id).where(Conversation.user_id == user_id)

    for model, scope in DELETE_ORDER:

        if scope == BY_CONVERSATION:
            await session.execute(delete(model).where(model.conversation_id.in_(conversation_ids)))

        else:
            await session.execute(delete(model).where(model.user_id == user_id))

    await session.execute(delete(User).where(User.id == user_id, User.is_demo))

    await session.commit()

    return paths


async def delete_files(paths: list[str]) -> None:

    """Remove each saved file, logging one that fails so the rest are still removed."""

    for path in paths:

        try:
            await delete_file(path)

        except Exception:
            log.exception("demo file %s could not be deleted", path)


async def clean_once() -> int:

    """Delete one batch of expired demo users and their files, and return how many users went."""

    settings = get_settings()
    cutoff = datetime.now(UTC) - timedelta(days=settings.DEMO_KEEP_DAYS)

    async with SessionLocal() as session:
        user_ids = await expired_demo_users(session, cutoff, settings.DEMO_CLEANUP_BATCH_SIZE)

    deleted = 0

    for user_id in user_ids:

        try:

            async with SessionLocal() as session:
                paths = await delete_user(session, user_id)

        except Exception:

            log.exception("demo user %s could not be deleted", user_id)

            continue

        await delete_files(paths)

        log.info("demo user %s deleted with %s files", user_id, len(paths))

        deleted += 1

    return deleted


async def run_forever() -> None:

    """Clean until stopped, the next batch straight away after a full one and otherwise once per interval, and close the pool on exit."""

    settings = get_settings()

    log.info("demo cleanup started")

    try:

        while True:

            try:
                deleted = await clean_once()

            except Exception:

                log.exception("demo cleanup batch failed")

                deleted = 0

            if deleted < settings.DEMO_CLEANUP_BATCH_SIZE:
                await asyncio.sleep(settings.DEMO_CLEANUP_INTERVAL_SECONDS)

    finally:

        await engine.dispose()

        log.info("demo cleanup stopped")


if __name__ == "__main__":

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    with suppress(KeyboardInterrupt):
        asyncio.run(run_forever())
