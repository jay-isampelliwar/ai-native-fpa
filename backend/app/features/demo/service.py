"""Business rules for demo users: make one with its own copy of the sample data, and count the chat messages it has sent."""

import logging
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.enums import CoverageStatus, GoalAssetTable, HoldingAssetType, MessageRole
from app.db.models import (
    Assumption,
    BankAccount,
    Conversation,
    Expense,
    Goal,
    GoalAllocation,
    Holding,
    IncomeSource,
    InsurancePolicy,
    Loan,
    Message,
    MutualFund,
    PhysicalAsset,
    RetirementAccount,
    Stock,
    User,
    )
from app.features.coverage.repository import CoverageRepository
from app.features.demo import sample
from app.features.demo.exceptions import DemoLimitReached
from app.features.demo.limits import take_demo_slot


log = logging.getLogger(__name__)

PAISE = Decimal("0.01")

DEMO_EMAIL_DOMAIN = "demo.finmate.invalid"


def to_paise(amount: Decimal) -> Decimal:

    """Round an amount to whole paise."""

    return amount.quantize(PAISE, rounding=ROUND_HALF_UP)


def coverage_for(holdings: dict[str, Holding]) -> dict[str, CoverageStatus]:

    """The sample's section statuses, with holdings left pending when none could be saved, so the app never claims stocks it does not have."""

    if holdings:
        return sample.COVERAGE

    return {**sample.COVERAGE, "holdings": CoverageStatus.pending}


class DemoService:

    """The steps behind the demo routes for one request, sharing that request's session."""

    def __init__(self, session: AsyncSession) -> None:

        """Keep the request's session, so every write lands in one commit."""

        self.session = session

    async def start(self, ip: str) -> User:

        """Make a demo user with the sample data and commit, unless this address or today has made too many already."""

        if not await take_demo_slot(ip):
            raise DemoLimitReached

        user = User(
            **sample.PROFILE,
            email=f"demo-{uuid4().hex[:12]}@{DEMO_EMAIL_DOMAIN}",
            password_hash=None,
            is_demo=True,
            )

        self.session.add(user)

        await self.session.flush()

        await self.copy_sample(user.id)

        await self.session.commit()

        log.info("demo user %s created", user.id)

        return user

    async def copy_sample(self, user_id: int) -> None:

        """Save the user's own copy of every sample row, linking loans, goals and allocations by the ids the database gives."""

        today = date.today()

        self.session.add_all(IncomeSource(user_id=user_id, **values) for values in sample.INCOME)
        self.session.add_all(Expense(user_id=user_id, **values) for values in sample.EXPENSES)
        self.session.add_all(InsurancePolicy(user_id=user_id, **values) for values in sample.INSURANCE)

        banks = {key: BankAccount(user_id=user_id, as_of_date=today, **values) for key, values in sample.BANK_ACCOUNTS.items()}
        retirement = {
            key: RetirementAccount(user_id=user_id, as_of_date=today, **values)
            for key, values in sample.RETIREMENT_ACCOUNTS.items()
            }
        physical = {key: PhysicalAsset(user_id=user_id, **values) for key, values in sample.PHYSICAL_ASSETS.items()}
        goals = {key: Goal(user_id=user_id, **values) for key, values in sample.GOALS.items()}
        holdings = await self.build_holdings(user_id, today)

        self.session.add_all([*banks.values(), *retirement.values(), *physical.values(), *goals.values(), *holdings.values()])

        await self.session.flush()

        self.session.add_all(
            Loan(
                user_id=user_id,
                physical_asset_id=physical[loan.against].id if loan.against else None,
                **loan.values,
                )
            for loan in sample.LOANS
            )

        assets = {
            GoalAssetTable.bank_accounts: banks,
            GoalAssetTable.retirement_accounts: retirement,
            }

        self.session.add_all(
            GoalAllocation(
                user_id=user_id,
                goal_id=goals[allocation.goal].id,
                asset_table=allocation.asset_table,
                asset_id=assets[allocation.asset_table][allocation.asset].id,
                allocation_pct=allocation.allocation_pct,
                )
            for allocation in sample.ALLOCATIONS
            )

        self.session.add_all(Assumption(user_id=user_id, key=key, value=value) for key, value in sample.ASSUMPTIONS.items())

        await CoverageRepository(self.session).set_statuses(user_id, coverage_for(holdings))

    async def build_holdings(
        self,
        user_id: int,
        today: date,
        ) -> dict[str, Holding]:

        """One holding per sample stock or fund found by ISIN in the master tables, valued at its latest price; a missing ISIN is skipped."""

        isins = [holding.isin for holding in sample.HOLDINGS]

        stocks = {stock.isin: stock for stock in await self.session.scalars(select(Stock).where(Stock.isin.in_(isins)))}
        funds = {fund.isin: fund for fund in await self.session.scalars(select(MutualFund).where(MutualFund.isin.in_(isins)))}

        built = {}

        for item in sample.HOLDINGS:

            if item.asset_type == HoldingAssetType.stock:
                instrument = stocks.get(item.isin)

            else:
                instrument = funds.get(item.isin)

            if instrument is None:

                log.error("demo sample %s skipped: ISIN %s is not in the master table, load market data", item.key, item.isin)

                continue

            if isinstance(instrument, Stock):
                price, priced_on = instrument.last_price, instrument.price_date

            else:
                price, priced_on = instrument.last_nav, instrument.nav_date

            built[item.key] = Holding(
                user_id=user_id,
                asset_type=item.asset_type,
                stock_id=instrument.id if isinstance(instrument, Stock) else None,
                mutual_fund_id=instrument.id if isinstance(instrument, MutualFund) else None,
                units=item.units,
                avg_buy_price=item.avg_buy_price,
                invested_amount=to_paise(item.units * item.avg_buy_price),
                current_value=to_paise(item.units * price) if price is not None else None,
                as_of_date=priced_on or today,
                )

        return built

    async def messages_used(self, user_id: int) -> int:

        """Count the chat messages this user has sent across all their conversations."""

        query = (
            select(func.count())
            .select_from(Message)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(Conversation.user_id == user_id, Message.role == MessageRole.user)
            )

        return await self.session.scalar(query)
