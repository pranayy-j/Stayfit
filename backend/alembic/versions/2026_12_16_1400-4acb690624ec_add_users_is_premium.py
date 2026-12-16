"""add users.is_premium

Premium users have no daily limit on voice updates; existing and new users start without it.

Revision ID: 4acb690624ec
Revises: f8a2e164876e
Create Date: 2026-12-16 14:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "4acb690624ec"
down_revision: str | Sequence[str] | None = "f8a2e164876e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "users",
        sa.Column("is_premium", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("users", "is_premium")
