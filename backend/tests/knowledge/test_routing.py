"""Tests for the fixed routing rules: spreadsheets, pictures, policies, statements, unclear files and the user's own choice."""

from app.features.documents.routing import Route, decide_route
from app.features.knowledge.reader import KnowledgePage


LOAN_AGREEMENT = """HOME LOAN AGREEMENT
This agreement is made between HDFC Bank Ltd, hereinafter the Lender, and the Borrower.
WHEREAS the Borrower has asked for a loan on the terms and conditions below.
7. Prepayment Charges
No prepayment charge applies to floating rate loans.
9. Event of Default
The Lender may recall the loan on an event of default."""

BANK_STATEMENT = """Statement of Account
Statement period 01/04/2026 to 30/04/2026
Opening balance 10,000.00
02/04/2026 UPI-SWIGGY 450.00 9,550.00
05/04/2026 SALARY APRIL 95,000.00 104,550.00
09/04/2026 ATM WITHDRAWAL 250.00 104,300.00
Closing balance 104,300.00"""


def test_spreadsheets_always_go_to_records() -> None:

    """A workbook or CSV is imported as records, without reading its words."""

    for ending in (".xlsx", ".xls", ".csv"):
        assert decide_route(ending, []).route == Route.records


def test_only_pictures_is_unsure() -> None:

    """A photo or a scanned PDF has no text to read, so the user is asked."""

    assert decide_route(".jpg", [KnowledgePage(1, picture=True)]).route == Route.unsure
    assert decide_route(".pdf", [KnowledgePage(1, picture=True), KnowledgePage(2, picture=True)]).route == Route.unsure


def test_loan_agreement_goes_to_search() -> None:

    """An agreement full of legal words is kept for search, with the words it matched as the reason."""

    decision = decide_route(".pdf", [KnowledgePage(1, LOAN_AGREEMENT)])

    assert decision.route == Route.knowledge
    assert decision.scores["policy_words"] >= 3
    assert "Policy or agreement words found" in decision.reasons[0]


def test_agreement_with_a_repayment_table_still_goes_to_search() -> None:

    """A mixed file, an agreement with a schedule table inside, goes fully to search."""

    schedule = [["Month", "EMI", "Balance"], ["01/05/2026", "45,000.00", "49,55,000.00"], ["01/06/2026", "45,000.00", "49,10,000.00"]]

    assert decide_route(".pdf", [KnowledgePage(1, LOAN_AGREEMENT, [schedule])]).route == Route.knowledge


def test_bank_statement_goes_to_records() -> None:

    """Statement words and lines with a date and an amount mean rows to import."""

    decision = decide_route(".pdf", [KnowledgePage(1, BANK_STATEMENT)])

    assert decision.route == Route.records
    assert decision.scores["ledger_lines"] >= 3


def test_unclear_text_is_unsure() -> None:

    """A letter with neither kind of words is not guessed; the user is asked."""

    letter = "Dear customer, thank you for choosing us. We look forward to serving you for many years to come."

    assert decide_route(".pdf", [KnowledgePage(1, letter)]).route == Route.unsure


def test_users_choice_wins() -> None:

    """Once the user says what the file is, the rules follow that every time."""

    assert decide_route(".pdf", [KnowledgePage(1, BANK_STATEMENT)], "knowledge").route == Route.knowledge
    assert decide_route(".jpg", [KnowledgePage(1, picture=True)], "records").route == Route.records


def test_same_file_gives_same_route() -> None:

    """The rules use no model, so the same pages always give the same answer."""

    pages = [KnowledgePage(1, LOAN_AGREEMENT)]

    assert decide_route(".pdf", pages).as_dict() == decide_route(".pdf", pages).as_dict()
