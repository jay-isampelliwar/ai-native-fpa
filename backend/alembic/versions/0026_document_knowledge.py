"""Add searchable policies and agreements: pgvector, the route and naming columns, document_chunks and document_facts."""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None

EMBEDDING_DIMENSIONS = 1536

NEW_STATUSES = (
    ("needs_route", "uploaded"),
    ("indexing", "rejected"),
    ("indexed", "indexing"),
    ("replaced", "indexed"),
    )

OLD_STATUSES = ("uploaded", "needs_mapping", "needs_password", "needs_consent", "parsed", "imported", "rejected", "failed")


def quoted(values: tuple[str, ...]) -> str:

    """Join status values into a quoted, comma separated SQL list."""

    return ", ".join(f"'{value}'" for value in values)


def upgrade() -> None:

    """Add the enum values in their own commit, then the vector extension, the new columns and both tables with their indexes."""

    with op.get_context().autocommit_block():

        for status, after in NEW_STATUSES:
            op.execute(f"ALTER TYPE document_status ADD VALUE IF NOT EXISTS '{status}' AFTER '{after}'")

        op.execute("ALTER TYPE outbox_event_type ADD VALUE IF NOT EXISTS 'document.index.requested'")

    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.add_column("documents", sa.Column("route", sa.String(20), nullable=True))
    op.add_column("documents", sa.Column("document_type", sa.String(100), nullable=True))
    op.add_column("documents", sa.Column("issuer", sa.String(200), nullable=True))
    op.add_column("documents", sa.Column("title", sa.String(255), nullable=True))
    op.add_column("documents", sa.Column("is_latest", sa.Boolean(), nullable=False, server_default=sa.text("true")))

    op.create_table(
        "document_chunks",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("document_id", sa.BigInteger(), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("page_end", sa.Integer(), nullable=False),
        sa.Column("heading", sa.Text(), nullable=True),
        sa.Column("section_type", sa.String(50), nullable=False),
        sa.Column("document_type", sa.String(100), nullable=True),
        sa.Column("issuer", sa.String(200), nullable=True),
        sa.Column("is_latest", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("embedding", Vector(EMBEDDING_DIMENSIONS), nullable=True),
        sa.Column("search_vector", postgresql.TSVECTOR(), sa.Computed("to_tsvector('english', content)", persisted=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("document_id", "chunk_index", name="uq_document_chunks_document_index"),
    )

    op.create_index("ix_document_chunks_user_document", "document_chunks", ["user_id", "document_id"])
    op.create_index("ix_document_chunks_user_type", "document_chunks", ["user_id", "document_type"])
    op.create_index("ix_document_chunks_search", "document_chunks", ["search_vector"], postgresql_using="gin")
    op.create_index(
        "ix_document_chunks_embedding",
        "document_chunks",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_with={"m": 16, "ef_construction": 64},
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )

    op.create_table(
        "document_facts",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("document_id", sa.BigInteger(), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("label", sa.String(200), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("number", sa.Numeric(20, 4), nullable=True),
        sa.Column("unit", sa.String(30), nullable=True),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_index("ix_document_facts_user_document", "document_facts", ["user_id", "document_id"])


def downgrade() -> None:

    """Drop both tables and the new columns, mark documents in the new states failed, and rebuild the enum without them."""

    op.drop_index("ix_document_facts_user_document", table_name="document_facts")
    op.drop_table("document_facts")

    op.drop_index("ix_document_chunks_embedding", table_name="document_chunks")
    op.drop_index("ix_document_chunks_search", table_name="document_chunks")
    op.drop_index("ix_document_chunks_user_type", table_name="document_chunks")
    op.drop_index("ix_document_chunks_user_document", table_name="document_chunks")
    op.drop_table("document_chunks")

    for column in ("is_latest", "title", "issuer", "document_type", "route"):
        op.drop_column("documents", column)

    new = tuple(status for status, _ in NEW_STATUSES)

    op.execute(f"UPDATE documents SET status = 'failed' WHERE status IN ({quoted(new)})")
    op.execute("ALTER TABLE documents ALTER COLUMN status DROP DEFAULT")
    op.execute("ALTER TYPE document_status RENAME TO document_status_old")
    op.execute(f"CREATE TYPE document_status AS ENUM ({quoted(OLD_STATUSES)})")
    op.execute("ALTER TABLE documents ALTER COLUMN status TYPE document_status USING status::text::document_status")
    op.execute("ALTER TABLE documents ALTER COLUMN status SET DEFAULT 'uploaded'")
    op.execute("DROP TYPE document_status_old")
