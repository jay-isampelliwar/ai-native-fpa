"""The document worker: a process that reads index requests from the Redis document stream, makes each policy or agreement searchable, then acknowledges it."""

import asyncio
import logging
import signal
from contextlib import suppress

import orjson

from app.core.config import get_settings
from app.core.redis import ack, claim_stale, close_redis, delivery_count, ensure_group, process_name, prune_consumers, publish_event, read_group
from app.db.enums import DocumentStatus, OutboxEventType
from app.db.models import Document
from app.db.session import SessionLocal, engine
from app.features.knowledge.service import index_document
from app.features.memory.worker import dead_stream
from app.observability.langfuse import shutdown_langfuse, start_langfuse


log = logging.getLogger(__name__)

ERROR_SLEEP_SECONDS = 1.0

GAVE_UP_MESSAGE = "This file could not be made searchable. Upload it again to try once more."


async def handle_index(payload: dict[str, int]) -> None:

    """Index one document still waiting in indexing and commit, skipping it when it moved on or is not the user's."""

    async with SessionLocal() as session:

        document = await session.get(Document, payload["document_id"])

        if document is None or document.user_id != payload["user_id"] or document.status != DocumentStatus.indexing:

            log.info("document %s is not waiting to be indexed, skipping", payload["document_id"])

            return

        await index_document(session, document)
        await session.commit()

    log.info("document %s is now %s", document.id, document.status.value)


async def give_up(payload: dict[str, int]) -> None:

    """Mark a document failed once its index request failed too often, so it never waits forever."""

    async with SessionLocal() as session:

        document = await session.get(Document, payload["document_id"])

        if document is not None and document.status == DocumentStatus.indexing:
            document.status = DocumentStatus.failed
            document.error_message = GAVE_UP_MESSAGE
            await session.commit()


async def process_entry(
    stream: str,
    group: str,
    entry_id: str,
    fields: dict[str, str],
    ) -> None:

    """Index the entry's document and acknowledge only after the commit, leaving it pending for a retry when indexing fails."""

    if fields.get("event_type") != OutboxEventType.document_index_requested.value:

        log.warning("document stream entry %s has type %s, acknowledging", entry_id, fields.get("event_type"))

        await ack(stream, group, entry_id)

        return

    try:
        await handle_index(orjson.loads(fields["payload"]))

    except Exception:

        log.exception("document stream entry %s failed, leaving it pending for retry", entry_id)

        return

    await ack(stream, group, entry_id)


async def dead_letter_if_exhausted(
    stream: str,
    group: str,
    entry_id: str,
    fields: dict[str, str],
    ) -> bool:

    """Move an entry delivered more times than the retry limit to the dead stream, mark its document failed, and acknowledge it."""

    if await delivery_count(stream, group, entry_id) <= get_settings().DOCUMENT_WORKER_RETRY_LIMIT:
        return False

    await publish_event(dead_stream(stream), {**fields, "source_entry_id": entry_id})

    with suppress(Exception):
        await give_up(orjson.loads(fields["payload"]))

    await ack(stream, group, entry_id)

    log.error("document stream entry %s failed too often, moved to %s", entry_id, dead_stream(stream))

    return True


async def run_once(
    stream: str,
    group: str,
    consumer: str,
    *,
    block_ms: int | None,
    ) -> int:

    """Retry stale pending entries, then read and index new ones, and return how many entries it handled."""

    settings = get_settings()
    claimed = await claim_stale(stream, group, consumer, settings.DOCUMENT_WORKER_CLAIM_AFTER_SECONDS * 1000, settings.DOCUMENT_WORKER_BATCH_SIZE)

    for entry_id, fields in claimed:

        if not await dead_letter_if_exhausted(stream, group, entry_id, fields):
            await process_entry(stream, group, entry_id, fields)

    fresh = await read_group(stream, group, consumer, settings.DOCUMENT_WORKER_BATCH_SIZE, block_ms)

    for entry_id, fields in fresh:
        await process_entry(stream, group, entry_id, fields)

    return len(claimed) + len(fresh)


async def start(
    stream: str,
    group: str,
    consumer: str,
    ) -> None:

    """Create the group and delete old idle consumers, retrying until Redis is reachable."""

    while True:

        try:

            await ensure_group(stream, group)
            await prune_consumers(stream, group, consumer, get_settings().REDIS_CONSUMER_PRUNE_AFTER_SECONDS * 1000)

            break

        except Exception:

            log.exception("document worker could not start, retrying")

            await asyncio.sleep(ERROR_SLEEP_SECONDS)

    log.info("document worker %s started on %s", consumer, stream)


async def consume_forever() -> None:

    """Start under this process's own consumer name, then index documents until cancelled."""

    settings = get_settings()
    stream = settings.REDIS_DOCUMENT_STREAM
    group = settings.REDIS_DOCUMENT_CONSUMER_GROUP
    consumer = process_name()

    await start(stream, group, consumer)

    while True:

        try:
            await run_once(stream, group, consumer, block_ms=settings.REDIS_BLOCK_MS)

        except Exception:

            log.exception("document worker loop failed")

            await asyncio.sleep(ERROR_SLEEP_SECONDS)


async def run_forever() -> None:

    """Start this process's Langfuse client, run the worker until stopped, and close Redis and the DB pool on exit."""

    start_langfuse(get_settings())

    try:
        await consume_forever()

    finally:

        shutdown_langfuse(get_settings())

        await close_redis()
        await engine.dispose()

        log.info("document worker stopped")


async def main() -> None:

    """Run the worker, stopping it the same way on SIGTERM as on Ctrl+C."""

    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, asyncio.current_task().cancel)

    with suppress(asyncio.CancelledError):
        await run_forever()


if __name__ == "__main__":

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    with suppress(KeyboardInterrupt):
        asyncio.run(main())
