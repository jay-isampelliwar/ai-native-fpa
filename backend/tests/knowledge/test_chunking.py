"""Tests for chunking: headings carried across pages, section types, size limits with overlap, and tables kept whole."""

from app.features.knowledge.chunking import (
    MAX_TOKENS,
    TABLE_KIND,
    TEXT_KIND,
    chunk_pages,
    heading_level,
    section_type,
    table_parts,
    )
from app.features.knowledge.reader import KnowledgePage


def test_heading_levels() -> None:

    """Named sections and capitals are level 1, numbered clauses go one level down per dot, and body text is no heading."""

    assert heading_level("Section 7") == 1
    assert heading_level("SCHEDULE OF CHARGES") == 1
    assert heading_level("7 Prepayment Charges") == 1
    assert heading_level("7.2 Fixed Rate Loans") == 2
    assert heading_level("No prepayment charge applies to floating rate loans.") is None


def test_chunks_carry_heading_path_and_page() -> None:

    """Each chunk starts with its heading path and keeps the page it came from, even when the heading was on an earlier page."""

    pages = [
        KnowledgePage(1, "7 Prepayment Charges\n7.1 Floating Rate Loans\nNo prepayment charge applies."),
        KnowledgePage(2, "The borrower may prepay in part at any time."),
        ]

    chunks = chunk_pages(pages)

    assert chunks[0].heading == "7 Prepayment Charges > 7.1 Floating Rate Loans"
    assert chunks[0].content.startswith("7 Prepayment Charges > 7.1 Floating Rate Loans\n\n")
    assert (chunks[0].page_number, chunks[0].page_end) == (1, 2)
    assert chunks[0].section_type == "prepayment"


def test_new_section_starts_a_new_chunk() -> None:

    """Text under a different heading is never packed into the same chunk."""

    pages = [KnowledgePage(1, "7 Prepayment Charges\nNo charge on floating loans.\n8 Claims\nIntimate the claim in 30 days.")]

    chunks = chunk_pages(pages)

    assert [chunk.heading for chunk in chunks] == ["7 Prepayment Charges", "8 Claims"]
    assert [chunk.section_type for chunk in chunks] == ["prepayment", "claims"]


def test_long_section_is_split_with_overlap() -> None:

    """A long section becomes several chunks under the size limit, each next one starting with the end of the one before."""

    sentences = " ".join(f"Clause sentence number {number} explains one rule of the policy." for number in range(200))
    chunks = chunk_pages([KnowledgePage(1, f"4 Benefits\n{sentences}")])

    assert len(chunks) > 1
    assert all(chunk.token_count <= MAX_TOKENS + 20 for chunk in chunks)
    assert all(chunk.kind == TEXT_KIND for chunk in chunks)

    last_of_first = chunks[0].content.rsplit(". ", 1)[-1]

    assert last_of_first.rstrip(".") in chunks[1].content


def test_table_is_its_own_chunk() -> None:

    """A table is kept whole as one chunk, with its cells joined by bars."""

    table = [["Charge", "Amount"], ["Processing fee", "0.5%"], ["Late payment", "2% a month"]]
    chunks = chunk_pages([KnowledgePage(1, "SCHEDULE OF CHARGES", [table])])

    assert len(chunks) == 1
    assert chunks[0].kind == TABLE_KIND
    assert "Processing fee | 0.5%" in chunks[0].content
    assert chunks[0].section_type == "fees"


def test_very_long_table_repeats_its_header() -> None:

    """A table too big for one chunk is cut into row groups, each starting with the header row."""

    rows = "\n".join(f"0{number}/05/2026 | 45,000.00 | {number * 1000}.00" for number in range(400))
    parts = table_parts(f"Month | EMI | Balance\n{rows}")

    assert len(parts) > 1
    assert all(part.startswith("Month | EMI | Balance\n") for part in parts)


def test_section_type_prefers_headings() -> None:

    """A word in the heading outweighs a passing word in the text, and nothing known gives other."""

    assert section_type(("12 Exclusions",), "A claim is not paid for these.") == "exclusions"
    assert section_type((), "Welcome to the family.") == "other"
