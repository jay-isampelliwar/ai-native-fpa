"""Cutting a policy or agreement into chunks by its own sections and clauses, each table whole, each chunk tagged with its heading path and section type."""

import re
from dataclasses import dataclass

from app.features.knowledge.reader import KnowledgePage


CHARS_PER_TOKEN = 4
TARGET_TOKENS = 450
MAX_TOKENS = 600
OVERLAP_TOKENS = 60
MAX_TABLE_TOKENS = 800
MAX_HEADING_CHARS = 90
MAX_PATH_DEPTH = 4

TEXT_KIND = "text"
TABLE_KIND = "table"

NAMED_HEADING = re.compile(r"^(section|clause|article|part|schedule|annexure|appendix|chapter)\s+[\w.()-]+\b", re.IGNORECASE)

NUMBERED_HEADING = re.compile(r"^(\d+(?:\.\d+){0,3})[.)]?\s+([A-Z][^.:;]{2,})$")

SENTENCE_END = re.compile(r"(?<=[.;:])\s+")

SECTION_TYPES = (
    ("definitions", ("definition", "interpretation", "meaning of")),
    ("prepayment", ("prepayment", "pre-payment", "foreclosure", "part payment", "pre-closure")),
    ("interest", ("interest rate", "rate of interest", "floating rate", "fixed rate", "repo rate", "benchmark")),
    ("repayment", ("repayment", "emi", "instalment", "installment", "amortisation", "amortization")),
    ("fees", ("charges", "fees", "fee ", "penal", "processing fee", "stamp duty")),
    ("premium", ("premium", "grace period", "lapse", "revival")),
    ("coverage", ("sum assured", "sum insured", "benefit", "coverage", "cover ")),
    ("exclusions", ("exclusion", "not covered", "waiting period")),
    ("claims", ("claim", "settlement", "intimation")),
    ("nominee", ("nominee", "nomination", "assignment")),
    ("default", ("default", "recall", "acceleration")),
    ("termination", ("termination", "cancellation", "free look", "surrender")),
    ("security", ("security", "mortgage", "hypothecation", "collateral", "guarantor")),
    ("tax", ("tax", "section 80", "section 10")),
    )

OTHER_SECTION = "other"

HEADING_WEIGHT = 3


@dataclass
class Block:

    """One paragraph or table in reading order, with the heading path it sits under and its page."""

    kind: str
    text: str
    page: int
    path: tuple[str, ...]


@dataclass
class Chunk:

    """One searchable piece: its text with the heading on top, its pages, its heading path and its section type."""

    index: int
    kind: str
    content: str
    page_number: int
    page_end: int
    heading: str | None
    section_type: str
    token_count: int


def tokens(text: str) -> int:

    """A close guess of the token count, about four characters each, without a tokenizer."""

    return max(1, len(text) // CHARS_PER_TOKEN)


def heading_level(line: str) -> int | None:

    """The level of a heading line, such as 1 for 'Section 7' or 'SCHEDULE OF CHARGES' and 2 for '7.2 Prepayment', or None for body text."""

    if len(line) > MAX_HEADING_CHARS:
        return None

    if NAMED_HEADING.match(line):
        return 1

    numbered = NUMBERED_HEADING.match(line)

    if numbered:
        return min(numbered.group(1).count(".") + 1, MAX_PATH_DEPTH)

    letters = [char for char in line if char.isalpha()]

    if len(letters) >= 4 and line.isupper() and not line.endswith((".", ",")):
        return 1

    return None


def with_heading(
    path: tuple[str, ...],
    line: str,
    level: int
    ) -> tuple[str, ...]:

    """The heading path after a new heading: everything above its level, then the heading itself."""

    return (*path[:level - 1], line)


def blocks_of(pages: list[KnowledgePage]) -> list[Block]:

    """Every paragraph and table in reading order, each under the headings seen so far, which carry across pages."""

    blocks: list[Block] = []
    path: tuple[str, ...] = ()

    for page in pages:

        paragraph: list[str] = []

        for raw in page.text.splitlines():

            line = " ".join(raw.split())
            level = heading_level(line) if line else None

            if level is None and line:
                paragraph.append(line)
                continue

            if paragraph:
                blocks.append(Block(TEXT_KIND, " ".join(paragraph), page.number, path))
                paragraph = []

            if level is not None:
                path = with_heading(path, line, level)

        if paragraph:
            blocks.append(Block(TEXT_KIND, " ".join(paragraph), page.number, path))

        for table in page.tables:
            blocks.append(Block(TABLE_KIND, "\n".join(" | ".join(row) for row in table), page.number, path))

    return blocks


def section_type(
    path: tuple[str, ...],
    text: str
    ) -> str:

    """The kind of section by fixed words: a word in the headings counts three times one in the text, and ties go to the earlier kind."""

    headings = " ".join(path).lower()
    body = text.lower()
    best, best_score = OTHER_SECTION, 0

    for name, words in SECTION_TYPES:

        score = sum(HEADING_WEIGHT * headings.count(word) + body.count(word) for word in words)

        if score > best_score:
            best, best_score = name, score

    return best


def split_long(text: str) -> list[str]:

    """Cut text longer than one chunk at sentence ends, and hard-cut any single sentence still too long."""

    limit = MAX_TOKENS * CHARS_PER_TOKEN
    pieces: list[str] = []

    for sentence in SENTENCE_END.split(text):

        while len(sentence) > limit:
            pieces.append(sentence[:limit])
            sentence = sentence[limit:]

        if sentence:
            pieces.append(sentence)

    return pieces


def overlap_tail(text: str) -> str:

    """The last few sentences of a chunk, about OVERLAP_TOKENS long, to start the next chunk of the same section with."""

    limit = OVERLAP_TOKENS * CHARS_PER_TOKEN
    tail = ""

    for sentence in reversed(SENTENCE_END.split(text)):

        if len(tail) + len(sentence) > limit:
            break

        tail = f"{sentence} {tail}".strip()

    return tail


def table_parts(text: str) -> list[str]:

    """A table as one part, or for a very long table, groups of rows that each repeat the header row."""

    limit = MAX_TABLE_TOKENS * CHARS_PER_TOKEN

    if len(text) <= limit:
        return [text]

    header, *rows = text.splitlines()
    parts: list[str] = []
    current: list[str] = []

    for row in rows:

        if current and len("\n".join([header, *current, row])) > limit:
            parts.append("\n".join([header, *current]))
            current = []

        current.append(row)

    if current:
        parts.append("\n".join([header, *current]))

    return parts


def build_chunk(
    index: int,
    kind: str,
    path: tuple[str, ...],
    body: str,
    pages: list[int]
    ) -> Chunk:

    """One chunk with its heading path on top, so the words of the heading are searchable with the body."""

    heading = " > ".join(path) or None
    content = f"{heading}\n\n{body}" if heading else body

    return Chunk(
        index=index,
        kind=kind,
        content=content,
        page_number=min(pages),
        page_end=max(pages),
        heading=heading,
        section_type=section_type(path, body),
        token_count=tokens(content),
        )


def chunk_pages(pages: list[KnowledgePage]) -> list[Chunk]:

    """Cut the pages into chunks: text packed up to the target size within one section with a small overlap, and each table on its own."""

    chunks: list[Chunk] = []
    target = TARGET_TOKENS * CHARS_PER_TOKEN
    body = ""
    body_pages: list[int] = []
    body_path: tuple[str, ...] = ()

    def flush() -> None:

        """Close the text being packed as one chunk."""

        nonlocal body, body_pages

        if body.strip():
            chunks.append(build_chunk(len(chunks), TEXT_KIND, body_path, body.strip(), body_pages))

        body = ""
        body_pages = []

    for block in blocks_of(pages):

        if block.kind == TABLE_KIND:

            for part in table_parts(block.text):
                chunks.append(build_chunk(len(chunks), TABLE_KIND, block.path, part, [block.page]))

            continue

        if block.path != body_path:
            flush()
            body_path = block.path

        for piece in split_long(block.text):

            if body and len(body) + len(piece) > target:
                tail = overlap_tail(body)
                flush()
                body = tail

            body = f"{body} {piece}".strip()
            body_pages.append(block.page)

    flush()

    return chunks
