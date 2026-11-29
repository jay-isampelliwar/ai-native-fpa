"""The model steps of indexing: naming a document's type and issuer, copying its key facts, and reading pages that are only pictures."""

import base64
import re
from decimal import Decimal, InvalidOperation

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.services.llm import llm_service


MAX_FACTS = 30

TYPE_NAME = re.compile(r"[^a-z0-9]+")

NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")

DESCRIBE_PROMPT = """You read the start of a document an Indian user uploaded, such as an insurance policy or a loan agreement.

Return:
- document_type: what kind of document it is, in a few lowercase words joined by underscores,
  such as home_loan_agreement, term_insurance_policy or health_insurance_policy.
  If one of the user's existing types below fits, return it exactly as written. Make a new one only when none fits.
- issuer: the bank, insurer or company that issued it, such as HDFC Bank or LIC, or null when not printed.
- title: the document's own title as printed, or a short plain title when none is printed.
- facts: the key terms printed in the document, such as loan amount, interest rate, tenure, EMI, sum assured,
  premium, policy term, start date, maturity date, policy number or loan account number.

Rules for facts:
- Copy each value exactly as printed. Never work out, convert or round a value.
- name is a short lowercase key joined by underscores, such as interest_rate. label is the plain words, such as Interest rate.
- unit is the unit printed with it, such as %, INR, months or years, or null.
- page is the page number the fact is on, from the page markers in the text.
- Leave out anything you are not sure of. Never guess.

The user's existing document types: {types}
"""

PICTURE_PROMPT = """You read one page of a policy or agreement that is a picture.
Write out all of its text in reading order, exactly as printed, keeping headings and clause numbers on their own lines.
Write a table as rows, with the cells of each row joined by " | ".
Write nothing else. When the page has no text, return an empty answer."""


class DocumentFactIn(BaseModel):

    """One key fact the model copied from the document."""

    name: str
    label: str
    value: str
    unit: str | None = None
    page: int | None = None


class DocumentDescription(BaseModel):

    """What the model says a document is, and the key facts it copied."""

    document_type: str
    issuer: str | None = None
    title: str
    facts: list[DocumentFactIn] = Field(default_factory=list)


def type_name(raw: str) -> str:

    """A document type as lowercase words joined by underscores, so the same type is always spelled one way."""

    return TYPE_NAME.sub("_", raw.lower()).strip("_")[:100] or "document"


def fact_number(value: str) -> Decimal | None:

    """The first number in a fact's printed value, without commas, or None when it has no number."""

    found = NUMBER.search(value)

    if found is None:
        return None

    try:
        return Decimal(found.group().replace(",", ""))

    except InvalidOperation:
        return None


def reuse_type(
    proposed: str,
    existing: list[str]
    ) -> str:

    """The user's existing type when the proposed one is the same after cleaning, else the cleaned proposal."""

    cleaned = type_name(proposed)

    for name in existing:

        if type_name(name) == cleaned:
            return name

    return cleaned


async def describe(
    text: str,
    existing_types: list[str]
    ) -> DocumentDescription:

    """Ask the model for the document's type, issuer, title and key facts from the start of its text, reusing an existing type that fits."""

    settings = get_settings()
    model = llm_service.get_model(settings.KNOWLEDGE_MODEL).with_structured_output(DocumentDescription, method="function_calling")
    prompt = DESCRIBE_PROMPT.format(types=", ".join(existing_types) or "none yet")
    found: DocumentDescription = await model.ainvoke([SystemMessage(content=prompt), HumanMessage(content=text[:settings.KNOWLEDGE_DESCRIBE_CHARS])])
    found.document_type = reuse_type(found.document_type, existing_types)
    found.facts = found.facts[:MAX_FACTS]

    return found


async def read_picture(
    image: bytes,
    mime_type: str
    ) -> str:

    """Ask the model to write out the text of one page that is only a picture."""

    model = llm_service.get_model(get_settings().KNOWLEDGE_MODEL)
    encoded = base64.b64encode(image).decode()
    reply = await model.ainvoke([
        SystemMessage(content=PICTURE_PROMPT),
        HumanMessage(content=[{"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{encoded}"}}]),
        ])

    return reply.content if isinstance(reply.content, str) else ""
