"""Tests for the pieces of search and indexing that need no database: rank fusion, the word query, type names, facts, and where events go."""

from decimal import Decimal
from types import SimpleNamespace

from app.agent.tools.policies import needs_approval
from app.db.enums import OutboxEventType
from app.features.knowledge.describe import fact_number, reuse_type, type_name
from app.features.knowledge.search import any_word_query, fuse
from app.features.outbox.publisher import stream_for
from app.core.config import get_settings


def chunk(chunk_id: int) -> SimpleNamespace:

    """A stand-in chunk with only an id, enough for fusion."""

    return SimpleNamespace(id=chunk_id)


def test_fusion_rewards_chunks_both_searches_found() -> None:

    """A chunk near the top of both lists beats one that is first in only one list."""

    first, both, words_only = chunk(1), chunk(2), chunk(3)
    hits = fuse({"meaning": [first, both], "words": [words_only, both]}, k=60, limit=3)

    assert hits[0].chunk is both
    assert hits[0].found_by == ["meaning", "words"]
    assert {hit.chunk.id for hit in hits} == {1, 2, 3}


def test_fusion_keeps_the_limit() -> None:

    """Only the asked number of hits come back."""

    hits = fuse({"meaning": [chunk(number) for number in range(10)]}, k=60, limit=5)

    assert [hit.chunk.id for hit in hits] == [0, 1, 2, 3, 4]


def test_word_query_matches_any_word() -> None:

    """A full question becomes an any-word search, with signs and stray marks dropped."""

    assert any_word_query("What's the pre-payment charge?") == "What or s or the or pre or payment or charge"
    assert any_word_query("?!") == ""


def test_type_names_are_spelled_one_way() -> None:

    """Types are lowercase words joined by underscores, and an existing type is reused when it is the same name."""

    assert type_name("Home Loan Agreement") == "home_loan_agreement"
    assert type_name("  ") == "document"
    assert reuse_type("Home loan agreement", ["home_loan_agreement", "term_insurance_policy"]) == "home_loan_agreement"
    assert reuse_type("Car Loan Agreement", ["home_loan_agreement"]) == "car_loan_agreement"


def test_fact_number_reads_the_first_number() -> None:

    """The number in a printed value is kept without commas, and a value with no number gives none."""

    assert fact_number("Rs. 50,00,000") == Decimal("5000000")
    assert fact_number("8.75% per annum") == Decimal("8.75")
    assert fact_number("Monthly") is None


def test_replacing_an_older_copy_needs_approval() -> None:

    """Keeping both copies is saved at once; replacing deletes search content, so the user approves first."""

    assert needs_approval("answer_document_version", {"document_id": 1, "keep_both": False})
    assert not needs_approval("answer_document_version", {"document_id": 1, "keep_both": True})


def test_index_requests_go_to_the_document_stream() -> None:

    """Index requests go to the document worker's stream, and memory events stay on the memory stream."""

    settings = get_settings()

    assert stream_for(SimpleNamespace(event_type=OutboxEventType.document_index_requested)) == settings.REDIS_DOCUMENT_STREAM
    assert stream_for(SimpleNamespace(event_type=OutboxEventType.memory_extract_requested)) == settings.REDIS_MEMORY_STREAM
