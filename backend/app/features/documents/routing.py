"""Fixed rules, with no model, that decide whether an upload is records to import or a policy or agreement to keep for search."""

import re
from dataclasses import dataclass, field
from enum import StrEnum

from app.db.enums import DocumentRoute
from app.features.knowledge.reader import KnowledgePage


SPREADSHEET_ENDINGS = {".xlsx", ".xls", ".csv"}

POLICY_WORDS = (
    "terms and conditions",
    "policyholder",
    "policy holder",
    "sum assured",
    "sum insured",
    "insured person",
    "nominee",
    "exclusions",
    "free look",
    "grace period",
    "claim procedure",
    "policy schedule",
    "loan agreement",
    "sanction letter",
    "borrower",
    "co-borrower",
    "lender",
    "foreclosure",
    "prepayment",
    "pre-payment",
    "schedule of charges",
    "event of default",
    "hypothecation",
    "mortgage",
    "hereinafter",
    "whereas",
    "indemnify",
    "governing law",
    "arbitration",
    "terms of the loan",
    )

STATEMENT_WORDS = (
    "statement of account",
    "account statement",
    "opening balance",
    "closing balance",
    "transaction date",
    "txn date",
    "value date",
    "narration",
    "cheque no",
    "chq no",
    "withdrawal",
    "folio no",
    "consolidated account statement",
    "holding statement",
    "statement period",
    "available balance",
    )

DATE = re.compile(r"\b\d{1,2}[-/ .](?:\d{1,2}|[a-z]{3})[-/ .]\d{2,4}\b")

AMOUNT = re.compile(r"\b\d[\d,]*\.\d{2}\b")

MIN_POLICY_WORDS = 3
MIN_POLICY_WORDS_PROSE = 2
MIN_STATEMENT_WORDS = 2
MIN_LEDGER_LINES = 3
MANY_LEDGER_LINES = 10
PROSE_SHARE = 0.6


class Route(StrEnum):

    """What the rules decided: rows to import, text to keep for search, or unsure so the user is asked."""

    records = "records"
    knowledge = "knowledge"
    unsure = "unsure"


@dataclass
class RouteDecision:

    """The route the rules picked, the plain reasons why, and the counts behind it, kept on the document for review."""

    route: Route
    reasons: list[str] = field(default_factory=list)
    scores: dict[str, float] = field(default_factory=dict)

    def as_dict(self) -> dict[str, object]:

        """The decision as plain JSON for the document summary."""

        return {"route": self.route.value, "reasons": self.reasons, "scores": self.scores}


def found_words(
    text: str,
    words: tuple[str, ...]
    ) -> list[str]:

    """The listed words and phrases that appear in the text, each counted once."""

    return [word for word in words if word in text]


def ledger_lines(pages: list[KnowledgePage]) -> int:

    """How many lines or table rows hold both a date and an amount, the shape of a statement's transactions."""

    lines = [line for page in pages for line in page.text.lower().splitlines()]
    rows = [" ".join(row).lower() for page in pages for table in page.tables for row in table]

    return sum(1 for line in [*lines, *rows] if DATE.search(line) and AMOUNT.search(line))


def prose_share(pages: list[KnowledgePage]) -> float:

    """How much of the readable text is prose rather than table cells, from 0 to 1."""

    prose = sum(len(page.text) for page in pages)
    cells = sum(len(cell) for page in pages for table in page.tables for row in table for cell in row)

    return prose / (prose + cells) if prose + cells else 0.0


def decide_route(
    ending: str,
    pages: list[KnowledgePage],
    choice: str | None = None
    ) -> RouteDecision:

    """Pick the route the same way every time: the user's choice first, then the file kind, then the words and the shape of the text."""

    if choice in (DocumentRoute.records, DocumentRoute.knowledge):
        return RouteDecision(Route(choice), ["You picked this"])

    if ending in SPREADSHEET_ENDINGS:
        return RouteDecision(Route.records, ["Spreadsheets and CSV files are always imported as records"])

    if all(page.picture for page in pages):
        return RouteDecision(Route.unsure, ["The file has only pictures, so its kind cannot be read without the model"])

    text = " ".join(" ".join(page.all_text().lower().split()) for page in pages)
    policy = found_words(text, POLICY_WORDS)
    statement = found_words(text, STATEMENT_WORDS)
    ledger = ledger_lines(pages)
    share = prose_share(pages)
    scores = {"policy_words": len(policy), "statement_words": len(statement), "ledger_lines": ledger, "prose_share": round(share, 2)}

    if len(policy) > len(statement) and (len(policy) >= MIN_POLICY_WORDS or (len(policy) >= MIN_POLICY_WORDS_PROSE and not statement and share >= PROSE_SHARE)):
        return RouteDecision(Route.knowledge, [f"Policy or agreement words found: {', '.join(policy[:5])}"], scores)

    if len(statement) >= MIN_STATEMENT_WORDS and len(statement) > len(policy) and ledger >= MIN_LEDGER_LINES:
        return RouteDecision(Route.records, [f"Statement words found: {', '.join(statement[:5])}", f"{ledger} lines with a date and an amount"], scores)

    if statement and ledger >= MANY_LEDGER_LINES and len(policy) <= 1:
        return RouteDecision(Route.records, [f"{ledger} lines with a date and an amount, like a statement"], scores)

    return RouteDecision(Route.unsure, ["The words and layout do not clearly match a statement or a policy"], scores)
