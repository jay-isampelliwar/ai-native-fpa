"""Database reads and writes for searchable documents: their chunks, facts, versions, and the vector and keyword searches."""

from dataclasses import dataclass
from typing import Any

from sqlalchemy import Select, and_, delete, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.enums import DocumentRoute, DocumentStatus
from app.db.models import Document, DocumentChunk, DocumentFact
from app.features.knowledge.chunking import Chunk


SEARCH_LANGUAGE = "english"


@dataclass
class SearchFilters:

    """The filters every search applies: always the user, then any document, type, issuer or section asked for, and only the latest copy unless told."""

    user_id: int
    document_id: int | None = None
    document_type: str | None = None
    issuer: str | None = None
    section_type: str | None = None
    include_older: bool = False


class KnowledgeRepository:

    """All searchable-document queries for one unit of work, sharing the caller's session."""

    def __init__(self, session: AsyncSession) -> None:

        """Keep the caller's session."""

        self.session = session

    async def replace_chunks(
        self,
        document: Document,
        chunks: list[Chunk]
        ) -> None:

        """Swap a document's chunks and facts for a fresh set with no vectors yet, so reading it again never leaves old pieces behind."""

        await self.session.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
        await self.session.execute(delete(DocumentFact).where(DocumentFact.document_id == document.id))
        self.add_chunks(document, chunks)

    def add_chunks(
        self,
        document: Document,
        chunks: list[Chunk],
        start: int = 0
        ) -> None:

        """Add chunks to the document, numbered on from start, with no vectors yet."""

        self.session.add_all([
            DocumentChunk(
                user_id=document.user_id,
                document_id=document.id,
                chunk_index=start + chunk.index,
                kind=chunk.kind,
                page_number=chunk.page_number,
                page_end=chunk.page_end,
                heading=chunk.heading,
                section_type=chunk.section_type,
                content=chunk.content,
                token_count=chunk.token_count,
                )
            for chunk in chunks
            ])

    async def chunks(self, document_id: int) -> list[DocumentChunk]:

        """One document's chunks in file order."""

        result = await self.session.scalars(
            select(DocumentChunk).where(DocumentChunk.document_id == document_id).order_by(DocumentChunk.chunk_index)
            )

        return list(result)

    async def label_chunks(self, document: Document) -> None:

        """Copy the document's type, issuer and latest flag onto its chunks, so search filters without a join."""

        await self.session.execute(
            update(DocumentChunk)
            .where(DocumentChunk.document_id == document.id)
            .values(document_type=document.document_type, issuer=document.issuer, is_latest=document.is_latest)
            )

    async def replace_facts(
        self,
        document: Document,
        facts: list[DocumentFact]
        ) -> None:

        """Swap the document's key facts for a fresh set."""

        await self.session.execute(delete(DocumentFact).where(DocumentFact.document_id == document.id))
        self.session.add_all(facts)

    async def facts(
        self,
        user_id: int,
        document_ids: list[int]
        ) -> list[DocumentFact]:

        """The key facts of these documents of the user, in the order they were found."""

        if not document_ids:
            return []

        result = await self.session.scalars(
            select(DocumentFact)
            .where(DocumentFact.user_id == user_id, DocumentFact.document_id.in_(document_ids))
            .order_by(DocumentFact.document_id, DocumentFact.id)
            )

        return list(result)

    async def existing_types(self, user_id: int) -> list[str]:

        """Every document type the user's searchable documents already have, so a new upload reuses the same name."""

        result = await self.session.scalars(
            select(Document.document_type)
            .where(Document.user_id == user_id, Document.route == DocumentRoute.knowledge, Document.document_type.is_not(None))
            .distinct()
            )

        return sorted(result)

    async def searchable(self, user_id: int) -> list[Document]:

        """The user's documents that can be searched, newest first."""

        result = await self.session.scalars(
            select(Document)
            .where(Document.user_id == user_id, Document.status == DocumentStatus.indexed)
            .order_by(Document.created_at.desc())
            )

        return list(result)

    async def same_kind(self, document: Document) -> list[Document]:

        """The user's other searchable documents with the same type and issuer, which this upload may be a newer copy of."""

        if document.document_type is None:
            return []

        issuer = func.lower(Document.issuer) == document.issuer.lower() if document.issuer else Document.issuer.is_(None)
        result = await self.session.scalars(
            select(Document).where(
                Document.user_id == document.user_id,
                Document.id != document.id,
                Document.status == DocumentStatus.indexed,
                Document.document_type == document.document_type,
                issuer,
                )
            )

        return list(result)

    async def drop_content(self, document_id: int) -> None:

        """Delete a document's chunks and facts, once a newer copy replaces it."""

        await self.session.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
        await self.session.execute(delete(DocumentFact).where(DocumentFact.document_id == document_id))

    def filtered(
        self,
        query: Select[Any],
        filters: SearchFilters
        ) -> Select[Any]:

        """Add the search filters to a chunk query; the user filter is always there."""

        conditions = [DocumentChunk.user_id == filters.user_id, DocumentChunk.embedding.is_not(None)]

        if filters.document_id is not None:
            conditions.append(DocumentChunk.document_id == filters.document_id)

        if filters.document_type:
            conditions.append(DocumentChunk.document_type == filters.document_type)

        if filters.issuer:
            conditions.append(DocumentChunk.issuer.ilike(f"%{filters.issuer}%"))

        if filters.section_type:
            conditions.append(DocumentChunk.section_type == filters.section_type)

        if not filters.include_older:
            conditions.append(DocumentChunk.is_latest.is_(True))

        return query.where(and_(*conditions))

    async def vector_search(
        self,
        vector: list[float],
        filters: SearchFilters,
        limit: int,
        ef_search: int
        ) -> list[tuple[DocumentChunk, float]]:

        """The chunks closest in meaning to the question, with their cosine distance, using the HNSW index."""

        await self.session.execute(text(f"SET LOCAL hnsw.ef_search = {int(ef_search)}"))
        await self.session.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))

        distance = DocumentChunk.embedding.cosine_distance(vector).label("distance")
        query = self.filtered(select(DocumentChunk, distance), filters).order_by(distance).limit(limit)
        result = await self.session.execute(query)

        return [(chunk, float(found)) for chunk, found in result.all()]

    async def keyword_search(
        self,
        question: str,
        filters: SearchFilters,
        limit: int
        ) -> list[tuple[DocumentChunk, float]]:

        """The chunks that hold the question's words, best match first, using the full-text index."""

        terms = func.websearch_to_tsquery(SEARCH_LANGUAGE, question)
        rank = func.ts_rank_cd(DocumentChunk.search_vector, terms).label("rank")
        query = (
            self.filtered(select(DocumentChunk, rank), filters)
            .where(DocumentChunk.search_vector.op("@@")(terms))
            .order_by(rank.desc())
            .limit(limit)
            )
        result = await self.session.execute(query)

        return [(chunk, float(found)) for chunk, found in result.all()]
