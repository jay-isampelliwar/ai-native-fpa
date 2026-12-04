"""Tests that a demo user gets the sample data, hits its message cap, is found once expired and is deleted with everything it owns, on real Postgres and Redis."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select, update
from starlette.requests import Request

from app.core.config import get_settings
from app.core.redis import get_redis
from app.db.enums import CoverageStatus, GoalAssetTable
from app.db.models import (
    Assumption,
    BankAccount,
    DataCoverage,
    Expense,
    Goal,
    GoalAllocation,
    Holding,
    InsurancePolicy,
    Loan,
    MutualFund,
    PhysicalAsset,
    RetirementAccount,
    Stock,
    User,
    )
from app.db.session import SessionLocal
from app.features.coverage.service import SECTIONS
from app.features.demo import cleanup, limits, sample, service
from app.features.demo.exceptions import DemoMessagesUsedUp
from app.features.demo.service import DemoService
from app.features.runs.service import RunService
from tests.support import create_user, delete_user_data, seed_run


async def always_allowed(ip: str) -> bool:

    """Let every demo start through, so these tests do not use up the real daily count."""

    return True


async def count_rows(model: type, user_id: int) -> int:

    """How many rows of this table belong to the user."""

    async with SessionLocal() as session:
        return await session.scalar(select(func.count()).select_from(model).where(model.user_id == user_id))


@pytest.fixture
async def demo_user_id(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[int]:

    """Make a demo user with the sample data, then delete it with everything it owns."""

    monkeypatch.setattr(service, "take_demo_slot", always_allowed)

    async with SessionLocal() as session:
        user = await DemoService(session).start("test")

    try:
        yield user.id

    finally:

        async with SessionLocal() as session:
            await cleanup.delete_user(session, user.id)


async def test_start_copies_the_sample(demo_user_id: int) -> None:

    """The new user is a demo user with no password and its own copy of every sample row."""

    async with SessionLocal() as session:

        user = await session.get(User, demo_user_id)
        coverage = await session.get(DataCoverage, demo_user_id)

        isins = [holding.isin for holding in sample.HOLDINGS]
        known = await session.scalar(select(func.count()).select_from(Stock).where(Stock.isin.in_(isins)))
        known += await session.scalar(select(func.count()).select_from(MutualFund).where(MutualFund.isin.in_(isins)))

        loans_on_flat = await session.scalar(
            select(func.count()).select_from(Loan).where(Loan.user_id == demo_user_id, Loan.physical_asset_id.is_not(None))
            )

    assert user.is_demo
    assert user.password_hash is None
    assert user.city == "New Delhi"
    assert coverage.loans == CoverageStatus.provided
    assert coverage.credit_cards == CoverageStatus.none

    assert await count_rows(Expense, demo_user_id) == len(sample.EXPENSES)
    assert await count_rows(BankAccount, demo_user_id) == len(sample.BANK_ACCOUNTS)
    assert await count_rows(RetirementAccount, demo_user_id) == len(sample.RETIREMENT_ACCOUNTS)
    assert await count_rows(PhysicalAsset, demo_user_id) == len(sample.PHYSICAL_ASSETS)
    assert await count_rows(Loan, demo_user_id) == len(sample.LOANS)
    assert await count_rows(InsurancePolicy, demo_user_id) == len(sample.INSURANCE)
    assert await count_rows(Goal, demo_user_id) == len(sample.GOALS)
    assert await count_rows(Assumption, demo_user_id) == len(sample.ASSUMPTIONS)
    assert await count_rows(Holding, demo_user_id) == known
    assert loans_on_flat == 2


async def test_allocations_point_at_the_users_own_rows(demo_user_id: int) -> None:

    """Every sample allocation is saved, each for one of this user's goals."""

    async with SessionLocal() as session:

        goal_ids = set(await session.scalars(select(Goal.id).where(Goal.user_id == demo_user_id)))
        allocations = list(await session.scalars(select(GoalAllocation).where(GoalAllocation.user_id == demo_user_id)))

    assert len(allocations) == len(sample.ALLOCATIONS)
    assert {allocation.goal_id for allocation in allocations} <= goal_ids


def test_sample_never_links_a_holding_to_a_goal() -> None:

    """Goal progress does not count stocks and funds, and the app refuses such links, so the sample has none."""

    assert all(allocation.asset_table != GoalAssetTable.holdings for allocation in sample.ALLOCATIONS)


def test_every_section_has_a_status() -> None:

    """The sample sets every coverage section, so the planner never asks the visitor for one, such as tax details."""

    assert set(sample.COVERAGE) == set(SECTIONS)
    assert CoverageStatus.pending not in sample.COVERAGE.values()


def test_holdings_stay_pending_when_none_could_be_saved() -> None:

    """With no stock or fund found in the market data, coverage does not claim holdings were given."""

    assert service.coverage_for({})["holdings"] == CoverageStatus.pending
    assert service.coverage_for({"itc": Holding()})["holdings"] == CoverageStatus.provided


async def test_demo_user_is_stopped_at_the_message_cap(demo_user_id: int, monkeypatch: pytest.MonkeyPatch) -> None:

    """Once the demo user has sent the allowed number of messages, the next one is refused."""

    monkeypatch.setattr(get_settings(), "DEMO_MAX_MESSAGES", 1)

    async with SessionLocal() as session:
        await RunService(session).check_demo_messages(demo_user_id)

    await seed_run(demo_user_id)

    async with SessionLocal() as session:

        with pytest.raises(DemoMessagesUsedUp):
            await RunService(session).check_demo_messages(demo_user_id)


async def test_normal_user_has_no_message_cap(monkeypatch: pytest.MonkeyPatch) -> None:

    """A user who signed up is never counted, whatever the demo cap is."""

    monkeypatch.setattr(get_settings(), "DEMO_MAX_MESSAGES", 0)

    user_id = await create_user()

    try:

        async with SessionLocal() as session:
            await RunService(session).check_demo_messages(user_id)

    finally:
        await delete_user_data(user_id)


async def test_only_old_idle_demo_users_expire(demo_user_id: int) -> None:

    """A demo user is picked once it is older than the cutoff, and skipped while a reply is queued for it."""

    cutoff = datetime.now(UTC) - timedelta(days=7)

    async with SessionLocal() as session:
        assert demo_user_id not in await cleanup.expired_demo_users(session, cutoff, 1000)

    async with SessionLocal() as session:

        await session.execute(update(User).where(User.id == demo_user_id).values(created_at=cutoff - timedelta(hours=1)))

        await session.commit()

        assert demo_user_id in await cleanup.expired_demo_users(session, cutoff, 1000)

    await seed_run(demo_user_id)

    async with SessionLocal() as session:
        assert demo_user_id not in await cleanup.expired_demo_users(session, cutoff, 1000)


async def test_delete_user_removes_every_row(monkeypatch: pytest.MonkeyPatch) -> None:

    """Deleting a demo user with a chat leaves no row in any table it owned, and no user."""

    monkeypatch.setattr(service, "take_demo_slot", always_allowed)

    async with SessionLocal() as session:
        user = await DemoService(session).start("test")

    await seed_run(user.id)

    async with SessionLocal() as session:
        assert await cleanup.delete_user(session, user.id) == []

    for model, scope in cleanup.DELETE_ORDER:

        if scope == cleanup.BY_USER:
            assert await count_rows(model, user.id) == 0, model.__tablename__

    async with SessionLocal() as session:
        assert await session.get(User, user.id) is None


async def test_delete_user_never_removes_a_normal_user() -> None:

    """The last step only deletes a user marked as a demo user."""

    user_id = await create_user()

    try:

        async with SessionLocal() as session:
            await cleanup.delete_user(session, user_id)

        async with SessionLocal() as session:
            assert await session.get(User, user_id) is not None

    finally:
        await delete_user_data(user_id)


async def test_demo_slots_are_limited_per_address_and_per_day(monkeypatch: pytest.MonkeyPatch) -> None:

    """An address is refused after its hourly limit, and everyone is refused after the daily limit."""

    prefix = f"ai-native-fpa:test:{uuid4().hex}"
    settings = get_settings()

    monkeypatch.setattr(settings, "REDIS_DEMO_PREFIX", prefix)
    monkeypatch.setattr(settings, "DEMO_MAX_PER_IP_PER_HOUR", 2)
    monkeypatch.setattr(settings, "DEMO_MAX_PER_DAY", 3)

    try:
        assert await limits.take_demo_slot("a")
        assert await limits.take_demo_slot("a")
        assert not await limits.take_demo_slot("a")
        assert await limits.take_demo_slot("b")
        assert not await limits.take_demo_slot("c")

    finally:

        keys = [key async for key in get_redis().scan_iter(f"{prefix}:*")]

        if keys:
            await get_redis().delete(*keys)


def test_client_ip_prefers_the_frontend_hosts_header() -> None:

    """The address comes from the frontend host's header when it is there, and from the direct peer otherwise."""

    def request(headers: list[tuple[bytes, bytes]]) -> Request:

        """A bare request from peer 10.0.0.1 with these headers."""

        return Request({"type": "http", "headers": headers, "client": ("10.0.0.1", 1234)})

    assert limits.client_ip(request([(b"x-vercel-forwarded-for", b"1.2.3.4, 5.6.7.8")])) == "1.2.3.4"
    assert limits.client_ip(request([(b"x-real-ip", b"9.9.9.9")])) == "9.9.9.9"
    assert limits.client_ip(request([])) == "10.0.0.1"
