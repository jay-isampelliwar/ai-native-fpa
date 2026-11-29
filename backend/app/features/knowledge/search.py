"""Hybrid search over the user's policies and agreements: meaning search and word search, merged with reciprocal rank fusion."""

import re
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import DocumentChunk
from app.features.knowledge.embeddings import embed_query
from app.features.knowledge.repository import KnowledgeRepository, SearchFilters


WORD = re.compile(r"[A-Za-z0-9]+")

MAX_QUERY_WORDS = 30


@dataclass
class SearchHit:

    """One chunk the search kept, with its fused score and which searches found it."""

    chunk: DocumentChunk
    score: float
    found_by: list[str] = field(default_factory=list)


def any_word_query(question: str) -> str:

    """The question as a word search that matches any of its words, so a full sentence still finds chunks holding only some of them."""

    return " or ".join(WORD.findall(question)[:MAX_QUERY_WORDS])


def fuse(
    ranked: dict[str, list[DocumentChunk]],
    k: int,
    limit: int
    ) -> list[SearchHit]:

    """Merge ranked lists with reciprocal rank fusion: each list adds 1 / (k + rank) to a chunk, and the highest totals win."""

    hits: dict[int, SearchHit] = {}

    for name, chunks in ranked.items():

        for rank, chunk in enumerate(chunks, start=1):

            hit = hits.setdefault(chunk.id, SearchHit(chunk, 0.0))
            hit.score += 1 / (k + rank)
            hit.found_by.append(name)

    return sorted(hits.values(), key=lambda hit: (-hit.score, hit.chunk.id))[:limit]


async def search_chunks(
    session: AsyncSession,
    question: str,
    filters: SearchFilters,
    limit: int | None = None
    ) -> list[SearchHit]:

    """Run both searches under the same filters and fuse them, or find nothing when no chunk is close enough in meaning."""

    settings = get_settings()
    repository = KnowledgeRepository(session)
    candidates = settings.KNOWLEDGE_CANDIDATES

    vector = await embed_query(question)
    by_meaning = await repository.vector_search(vector, filters, candidates, settings.KNOWLEDGE_EF_SEARCH)
    words = any_word_query(question)
    by_words = await repository.keyword_search(words, filters, candidates) if words else []

    ranked = {
        "meaning": [chunk for chunk, distance in by_meaning if distance <= settings.KNOWLEDGE_MAX_DISTANCE],
        "words": [chunk for chunk, _ in by_words],
        }

    if not ranked["meaning"]:
        return []

    return fuse(ranked, settings.KNOWLEDGE_RRF_K, limit or settings.KNOWLEDGE_RESULTS)
