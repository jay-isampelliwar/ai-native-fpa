"""The one sample person every demo user starts with: profile, cash flow, assets, loans, cover, goals and assumptions."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.db.enums import (
    AssumptionKey,
    BankAccountType,
    CoverageStatus,
    ExpenseCategory,
    GoalAssetTable,
    GoalType,
    HoldingAssetType,
    IncomeSourceType,
    LoanType,
    PaymentFrequency,
    PhysicalAssetType,
    PolicyType,
    RetirementAccountType,
    RiskAppetite,
    )


@dataclass(frozen=True)
class SampleHolding:

    """One stock or fund the sample person owns, found in the master tables by its ISIN."""

    key: str
    asset_type: HoldingAssetType
    isin: str
    units: Decimal
    avg_buy_price: Decimal


@dataclass(frozen=True)
class SampleLoan:

    """One loan, with the key of the property it is taken against, if any."""

    against: str | None
    values: dict


@dataclass(frozen=True)
class SampleAllocation:

    """One share of an asset set aside for a goal."""

    goal: str
    asset_table: GoalAssetTable
    asset: str
    allocation_pct: Decimal


PROFILE = {
    "name": "Jay Isampelliwar",
    "date_of_birth": date(1998, 10, 14),
    "city": "New Delhi",
    "risk_appetite": RiskAppetite.high,
    "retirement_age": 60,
    "life_expectancy": 75,
    }

INCOME = [
    {
        "source_type": IncomeSourceType.salary,
        "name": "Salary",
        "amount": Decimal("143113"),
        "frequency": PaymentFrequency.monthly,
        "yearly_growth_rate": Decimal("5.6"),
        },
    ]

EXPENSES = [
    {"category": ExpenseCategory.groceries, "name": "Groceries & household", "amount": Decimal("2000"), "is_essential": True},
    {"category": ExpenseCategory.fuel, "name": "Transport & commute", "amount": Decimal("6000"), "is_essential": True},
    {"category": ExpenseCategory.electricity, "name": "Utilities", "amount": Decimal("3000"), "is_essential": True},
    {"category": ExpenseCategory.dining_out, "name": "Dining & lifestyle", "amount": Decimal("5000"), "is_essential": False},
    {"category": ExpenseCategory.subscriptions, "name": "Subscriptions", "amount": Decimal("1000"), "is_essential": False},
    {"category": ExpenseCategory.other, "name": "Other discretionary", "amount": Decimal("30000"), "is_essential": False},
    ]

BANK_ACCOUNTS = {
    "salary": {
        "bank_name": "Axis Bank",
        "account_type": BankAccountType.salary,
        "balance": Decimal("25000"),
        "interest_rate": Decimal("2.5"),
        },
    "savings": {
        "bank_name": "HDFC Bank",
        "account_type": BankAccountType.savings,
        "balance": Decimal("233000"),
        "interest_rate": Decimal("2.5"),
        },
    }

RETIREMENT_ACCOUNTS = {
    "ppf_axis": {
        "account_type": RetirementAccountType.ppf,
        "balance": Decimal("27612"),
        "interest_rate": Decimal("7.1"),
        "maturity_date": date(2040, 4, 1),
        },
    "ppf_uco": {
        "account_type": RetirementAccountType.ppf,
        "balance": Decimal("45950"),
        "interest_rate": Decimal("7.1"),
        "maturity_date": date(2038, 4, 1),
        },
    "epf": {
        "account_type": RetirementAccountType.epf,
        "balance": Decimal("329160"),
        "monthly_contribution": Decimal("3605"),
        "interest_rate": Decimal("8.25"),
        },
    }

PHYSICAL_ASSETS = {
    "flat": {
        "asset_type": PhysicalAssetType.real_estate,
        "name": "Flat in New Delhi",
        "current_value": Decimal("5500000"),
        "is_self_occupied": True,
        },
    "gold": {
        "asset_type": PhysicalAssetType.gold,
        "name": "Physical gold, 18 g",
        "current_value": Decimal("235872"),
        },
    }

LOANS = [
    SampleLoan("flat", {
        "loan_type": LoanType.home,
        "lender": "State Bank of India",
        "principal": Decimal("2356000"),
        "outstanding": Decimal("1917978"),
        "interest_rate": Decimal("7.65"),
        "emi": Decimal("22045"),
        "start_date": date(2022, 3, 28),
        "end_date": date(2037, 3, 28),
        }),
    SampleLoan("flat", {
        "loan_type": LoanType.home,
        "lender": "HDFC Bank",
        "principal": Decimal("1601000"),
        "outstanding": Decimal("1487783"),
        "interest_rate": Decimal("7.75"),
        "emi": Decimal("13946"),
        "start_date": date(2024, 3, 28),
        "end_date": date(2041, 9, 28),
        }),
    SampleLoan(None, {
        "loan_type": LoanType.personal,
        "lender": "ICICI Bank",
        "principal": Decimal("1104000"),
        "outstanding": Decimal("1075625"),
        "interest_rate": Decimal("10.9"),
        "emi": Decimal("23940"),
        "start_date": date(2026, 5, 28),
        "end_date": date(2031, 5, 28),
        }),
    SampleLoan(None, {
        "loan_type": LoanType.education,
        "lender": "Bank of Baroda",
        "principal": Decimal("483000"),
        "outstanding": Decimal("45150"),
        "interest_rate": Decimal("8"),
        "emi": Decimal("7525"),
        "start_date": date(2020, 1, 28),
        "end_date": date(2027, 1, 28),
        }),
    ]

INSURANCE = [
    {
        "policy_type": PolicyType.health,
        "insurer": "ICICI Lombard",
        "policy_name": "Elevate",
        "cover_amount": Decimal("5000000"),
        "premium": Decimal("16672"),
        "premium_frequency": PaymentFrequency.yearly,
        "start_date": date(2026, 4, 1),
        "renewal_date": date(2029, 4, 1),
        },
    ]

STOCK = HoldingAssetType.stock
FUND = HoldingAssetType.mutual_fund

HOLDINGS = [
    SampleHolding("itc", STOCK, "INE154A01025", Decimal("144"), Decimal("235")),
    SampleHolding("tata_motors", STOCK, "INE155A01022", Decimal("69"), Decimal("282")),
    SampleHolding("infosys", STOCK, "INE009A01021", Decimal("16"), Decimal("918")),
    SampleHolding("reliance", STOCK, "INE002A01018", Decimal("8"), Decimal("1102")),
    SampleHolding("power_mech", STOCK, "INE211R01019", Decimal("8"), Decimal("2174")),
    SampleHolding("hdfc_bank", STOCK, "INE040A01034", Decimal("30"), Decimal("690")),
    SampleHolding("bharti_airtel", STOCK, "INE397D01024", Decimal("10"), Decimal("1850")),
    SampleHolding("asian_paints", STOCK, "INE021A01026", Decimal("8"), Decimal("2600")),
    SampleHolding("kotak_multi_cap", FUND, "INF174KA1HV3", Decimal("951.2629"), Decimal("17.35")),
    SampleHolding("nippon_multi_cap", FUND, "INF204K01XF9", Decimal("47.1753"), Decimal("254")),
    SampleHolding("quant_elss", FUND, "INF966L01986", Decimal("17.1998"), Decimal("350")),
    SampleHolding("parag_parikh_flexi_cap", FUND, "INF879O01027", Decimal("551.2418"), Decimal("76.2")),
    SampleHolding("hdfc_balanced_advantage", FUND, "INF179K01WA6", Decimal("53.6821"), Decimal("503")),
    SampleHolding("uti_nifty_50", FUND, "INF789F01XA0", Decimal("149.0682"), Decimal("147.5")),
    ]

GOALS = {
    "retirement": {
        "goal_type": GoalType.retirement,
        "name": "Retirement",
        "target_amount": Decimal("9664326"),
        "target_year": 2058,
        "priority": 1,
        "inflation_rate": Decimal("7"),
        },
    "lifestyle": {
        "goal_type": GoalType.other,
        "name": "Lifestyle upgrade",
        "target_amount": Decimal("800000"),
        "target_year": 2030,
        "priority": 2,
        "inflation_rate": Decimal("20"),
        },
    }

FULL = Decimal("100")

ALLOCATIONS = [
    SampleAllocation("retirement", GoalAssetTable.retirement_accounts, "ppf_axis", FULL),
    SampleAllocation("retirement", GoalAssetTable.retirement_accounts, "ppf_uco", FULL),
    SampleAllocation("retirement", GoalAssetTable.retirement_accounts, "epf", FULL),
    SampleAllocation("lifestyle", GoalAssetTable.bank_accounts, "savings", FULL),
    SampleAllocation("lifestyle", GoalAssetTable.holdings, "kotak_multi_cap", FULL),
    SampleAllocation("lifestyle", GoalAssetTable.holdings, "nippon_multi_cap", FULL),
    SampleAllocation("lifestyle", GoalAssetTable.holdings, "quant_elss", FULL),
    SampleAllocation("lifestyle", GoalAssetTable.holdings, "itc", FULL),
    SampleAllocation("lifestyle", GoalAssetTable.holdings, "tata_motors", FULL),
    SampleAllocation("lifestyle", GoalAssetTable.holdings, "infosys", FULL),
    SampleAllocation("lifestyle", GoalAssetTable.holdings, "reliance", FULL),
    SampleAllocation("lifestyle", GoalAssetTable.holdings, "power_mech", FULL),
    ]

ASSUMPTIONS = {
    AssumptionKey.inflation: Decimal("7"),
    AssumptionKey.education_inflation: Decimal("8"),
    AssumptionKey.medical_inflation: Decimal("9"),
    AssumptionKey.equity_return: Decimal("12"),
    AssumptionKey.debt_return: Decimal("7.5"),
    AssumptionKey.gold_return: Decimal("8"),
    AssumptionKey.real_estate_return: Decimal("8"),
    AssumptionKey.salary_growth: Decimal("5.6"),
    AssumptionKey.post_retirement_return: Decimal("8.75"),
    }

PROVIDED = CoverageStatus.provided
NONE = CoverageStatus.none

COVERAGE = {
    "profile": PROVIDED,
    "family": NONE,
    "income": PROVIDED,
    "expenses": PROVIDED,
    "bank_accounts": PROVIDED,
    "fixed_deposits": NONE,
    "retirement_accounts": PROVIDED,
    "physical_assets": PROVIDED,
    "holdings": PROVIDED,
    "loans": PROVIDED,
    "credit_cards": NONE,
    "insurance": PROVIDED,
    "goals": PROVIDED,
    }
