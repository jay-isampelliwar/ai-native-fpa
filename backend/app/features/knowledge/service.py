"""The searchable-document flow: cut the text into chunks on upload, then in the worker read picture pages, name the document, copy its facts and embed every chunk."""

import asyncio
import logging
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.enums import DocumentRoute, DocumentStatus
from app.db.models import Document, DocumentChunk, DocumentFact
from app.features.documents.reader import IMAGE_ENDINGS, MIME_TYPES, file_kind
from app.features.documents.storage import load_file
from app.features.knowledge.chunking import chunk_pages
from app.features.knowledge.describe import DocumentDescription, describe, fact_number, read_picture
from app.features.knowledge.embeddings import embed_texts
from app.features.knowledge.reader import KnowledgePage, render_pictures
from app.features.knowledge.repository import KnowledgeRepository
from app.features.outbox.repository import OutboxRepository


log = logging.getLogger(__name__)

PICTURE_CONCURRENCY = 4

NO_TEXT_MESSAGE = "No text could be read from this file, so it cannot be searched."

LOCKED_PICTURES_NOTE = "{count} scanned page(s) were skipped, since the locked file cannot be opened again without its password."


class VersionNotExpected(ValueError):

    """A replace-or-keep answer for a document that has no older copy waiting for one."""


async def queue_indexing(
    session: AsyncSession,
    document: Document,
    pages: list[KnowledgePage]
    ) -> None:

    """Save the text pages as chunks with no vectors yet, note the picture pages, and ask the document worker to finish, all in the caller's commit."""

    chunks = chunk_pages([page for page in pages if not page.picture])
    pictures = [page.number for page in pages if page.picture]

    await KnowledgeRepository(session).replace_chunks(document, chunks)

    document.route = DocumentRoute.knowledge
    document.status = DocumentStatus.indexing
    document.error_message = None
    document.summary = {
        **document.summary,
        "page_count": len(pages),
        "picture_pages": pictures,
        "chunk_count": len(chunks),
        "sheets": [],
        "pending_mappings": [],
        "plans": [],
        "row_count": 0,
        }

    await session.flush()
    await OutboxRepository(session).add_document_index(document.id, document.user_id)


def marked_text(chunks: list[DocumentChunk]) -> str:

    """The chunks in file order with page markers, for the model to name the document and say which page each fact is on."""

    return "\n\n".join(f"[Page {chunk.page_number}]\n{chunk.content}" for chunk in chunks)


def fact_rows(
    document: Document,
    description: DocumentDescription
    ) -> list[DocumentFact]:

    """The model's facts as rows, each with the number in its value when it has one."""

    return [
        DocumentFact(
            user_id=document.user_id,
            document_id=document.id,
            name=fact.name[:100],
            label=fact.label[:200],
            value=fact.value,
            number=fact_number(fact.value),
            unit=fact.unit[:30] if fact.unit else None,
            page_number=fact.page,
            )
        for fact in description.facts
        ]


async def picture_pages(
    document: Document,
    numbers: list[int]
    ) -> list[KnowledgePage]:

    """Have the model write out the text of each picture page, a few at a time, keeping only pages that gave text."""

    data = await load_file(document.storage_path)
    ending = file_kind(document.original_filename, data)

    if ending in IMAGE_ENDINGS:
        pictures = {1: data}
        mime_type = MIME_TYPES[ending]

    else:
        pictures = await asyncio.to_thread(render_pictures, data, numbers)
        mime_type = "image/png"

    limit = asyncio.Semaphore(PICTURE_CONCURRENCY)

    async def one(number: int) -> KnowledgePage:

        """Read one picture page under the shared limit."""

        async with limit:
            return KnowledgePage(number=number, text=await read_picture(pictures[number], mime_type))

    pages = await asyncio.gather(*(one(number) for number in sorted(pictures)))

    return [page for page in pages if page.text.strip()]


async def add_picture_chunks(
    session: AsyncSession,
    document: Document,
    chunks: list[DocumentChunk]
    ) -> list[str]:

    """Read the picture pages into more chunks after the text ones, or note why they were skipped, and return the notes."""

    numbers = document.summary.get("picture_pages") or []

    if not numbers:
        return []

    if document.summary.get("locked"):
        return [LOCKED_PICTURES_NOTE.format(count=len(numbers))]

    pages = await picture_pages(document, numbers)
    KnowledgeRepository(session).add_chunks(document, chunk_pages(pages), start=len(chunks))
    await session.flush()

    return []


async def index_document(
    session: AsyncSession,
    document: Document
    ) -> None:

    """Finish a document waiting in indexing: read picture pages, name it, copy its facts, embed every chunk, and ask about any older copy."""

    repository = KnowledgeRepository(session)
    notes = await add_picture_chunks(session, document, await repository.chunks(document.id))
    chunks = await repository.chunks(document.id)

    if not chunks:
        document.status = DocumentStatus.failed
        document.error_message = NO_TEXT_MESSAGE

        return

    description = await describe(marked_text(chunks), await repository.existing_types(document.user_id))
    document.document_type = description.document_type
    document.issuer = description.issuer[:200] if description.issuer else None
    document.title = description.title[:255]
    document.is_latest = True

    vectors = await embed_texts([f"{document.title}\n{chunk.content}" for chunk in chunks])

    for chunk, vector in zip(chunks, vectors, strict=True):
        chunk.embedding = vector
        chunk.document_type = document.document_type
        chunk.issuer = document.issuer
        chunk.is_latest = True

    await repository.replace_facts(document, fact_rows(document, description))

    older = await repository.same_kind(document)
    summary: dict[str, Any] = {**document.summary, "chunk_count": len(chunks), "notes": notes}
    summary.pop("version_question", None)

    if older:
        summary["version_question"] = {"older": [{"id": item.id, "file": item.original_filename, "title": item.title} for item in older]}

    document.summary = summary
    document.status = DocumentStatus.indexed
    document.error_message = None


async def settle_version(
    session: AsyncSession,
    document: Document,
    keep_both: bool
    ) -> list[str]:

    """Act on the user's answer about older copies: delete their search content, or keep them searchable only when asked for older copies; returns their file names."""

    question = document.summary.get("version_question")

    if document.status != DocumentStatus.indexed or not question:
        raise VersionNotExpected("This document has no older copy waiting for your answer")

    repository = KnowledgeRepository(session)
    names = []

    for item in question["older"]:

        older = await session.get(Document, item["id"])

        if older is None or older.user_id != document.user_id or older.status != DocumentStatus.indexed:
            continue

        names.append(older.original_filename)

        if keep_both:
            older.is_latest = False
            await repository.label_chunks(older)
            continue

        await repository.drop_content(older.id)
        older.status = DocumentStatus.replaced
        older.summary = {**older.summary, "replaced_by": document.id}

    summary = {**document.summary, "version_answer": "keep_both" if keep_both else "replace"}
    summary.pop("version_question", None)
    document.summary = summary

    return names


def fact_view(fact: DocumentFact) -> dict[str, Any]:

    """One fact as plain JSON for the model and the review."""

    number = fact.number

    return {
        "name": fact.name,
        "label": fact.label,
        "value": fact.value,
        "number": str(number.normalize()) if isinstance(number, Decimal) else None,
        "unit": fact.unit,
        "page": fact.page_number,
        }
