"""Mark demo users, so a visitor can try the app with sample data and a cleanup job can remove them later."""

import sqlalchemy as sa
from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade() -> None:

    """Add the is_demo flag and a small index over only the demo users, oldest first."""

    op.add_column("users", sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false()))

    op.create_index(
        "ix_users_demo_created_at",
        "users",
        ["created_at"],
        postgresql_where=sa.text("is_demo"),
        )


def downgrade() -> None:

    """Drop the index and the flag."""

    op.drop_index("ix_users_demo_created_at", table_name="users")

    op.drop_column("users", "is_demo")
