"""Reading a policy or agreement page by page: its prose without the tables, each table on its own, and which pages are only pictures."""

import io
from dataclasses import dataclass, field

import pdfplumber
from pdfplumber.utils.exceptions import PdfminerException

from app.features.documents.reader import IMAGE_ENDINGS, MIN_PAGE_TEXT, PAGE_RENDER_DPI, PasswordNeeded, UnreadableFile, is_locked


MAX_KNOWLEDGE_PAGES = 300


@dataclass
class KnowledgePage:

    """One page as search needs it: the prose outside its tables, each table as rows of cell text, and whether it is only a picture."""

    number: int
    text: str = ""
    tables: list[list[list[str]]] = field(default_factory=list)
    picture: bool = False

    def all_text(self) -> str:

        """The prose and every table cell in one string, for the routing rules to scan."""

        cells = [" ".join(row) for table in self.tables for row in table]

        return "\n".join([self.text, *cells]).strip()


def clean_table(table: list[list[str | None]]) -> list[list[str]]:

    """One table with each cell's spaces squeezed and rows that are fully blank dropped."""

    rows = [[" ".join((value or "").split()) for value in row] for row in table]

    return [row for row in rows if any(row)]


def read_knowledge_pages(
    ending: str,
    data: bytes,
    password: str | None = None
    ) -> list[KnowledgePage]:

    """Read a PDF into pages of prose and tables, or a photo into one picture page; spreadsheets are never read this way."""

    if ending in IMAGE_ENDINGS:
        return [KnowledgePage(number=1, picture=True)]

    if ending != ".pdf":
        raise UnreadableFile("Only PDFs and photos can be kept as a searchable document")

    try:
        pdf = pdfplumber.open(io.BytesIO(data), password=password or "")

    except PdfminerException as exc:

        if is_locked(exc):
            raise PasswordNeeded("This PDF is locked. Give its password to read it.") from exc

        raise UnreadableFile("The PDF could not be opened. It may be damaged.") from exc

    with pdf:

        if len(pdf.pages) > MAX_KNOWLEDGE_PAGES:
            raise UnreadableFile(f"This PDF has {len(pdf.pages)} pages. Files of up to {MAX_KNOWLEDGE_PAGES} pages can be read.")

        return [read_page(number, page) for number, page in enumerate(pdf.pages, start=1)]


def read_page(
    number: int,
    page: pdfplumber.page.Page
    ) -> KnowledgePage:

    """One PDF page: its tables, the text left once the tables are cut out, and picture when there is too little text."""

    found = page.find_tables()
    tables = [clean_table(table.extract()) for table in found]
    tables = [table for table in tables if len(table) > 1]
    prose = page

    for table in found:
        prose = prose.outside_bbox(table.bbox)

    text = (prose.extract_text() or "").strip()

    if len(text) < MIN_PAGE_TEXT and not tables:
        return KnowledgePage(number=number, picture=True)

    return KnowledgePage(number=number, text=text, tables=tables)


def render_pictures(
    data: bytes,
    numbers: list[int],
    password: str | None = None
    ) -> dict[int, bytes]:

    """Draw the asked PDF pages as PNG pictures, by page number, for the model to read."""

    pictures = {}

    with pdfplumber.open(io.BytesIO(data), password=password or "") as pdf:

        for number in numbers:

            buffer = io.BytesIO()
            pdf.pages[number - 1].to_image(resolution=PAGE_RENDER_DPI).original.save(buffer, format="PNG")
            pictures[number] = buffer.getvalue()

    return pictures
