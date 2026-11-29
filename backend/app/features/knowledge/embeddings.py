"""Turning chunk text and search questions into vectors with the OpenAI embedding model, built once and shared."""

from functools import lru_cache

from langchain_openai import OpenAIEmbeddings

from app.core.config import get_settings
from app.db.models.documents import EMBEDDING_DIMENSIONS


@lru_cache
def embedder() -> OpenAIEmbeddings:

    """The embedding model, built on first use with the size the vector column expects."""

    settings = get_settings()

    return OpenAIEmbeddings(model=settings.EMBEDDING_MODEL, api_key=settings.OPENAI_API_KEY, dimensions=EMBEDDING_DIMENSIONS)


async def embed_texts(texts: list[str]) -> list[list[float]]:

    """Vectors for many texts, sent in batches so one large document does not make one huge request."""

    size = get_settings().EMBEDDING_BATCH_SIZE
    vectors: list[list[float]] = []

    for start in range(0, len(texts), size):
        vectors.extend(await embedder().aembed_documents(texts[start:start + size]))

    return vectors


async def embed_query(text: str) -> list[float]:

    """The vector for one search question."""

    return await embedder().aembed_query(text)
