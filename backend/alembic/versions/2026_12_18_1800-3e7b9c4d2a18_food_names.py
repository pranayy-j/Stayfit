"""food names: find a food already in the chart by meaning

Starts the food data over again: every voice update, eating log, calorie-chart food and portion
is deleted (users, sign-ins and the everyday units stay), since foods stored so far have no
names to match against. Then:
- food_names: each chart food's names (English, Hindi in Latin script, singular and plural)
  with a Voyage embedding, to find the food when a new name for it is said.
- calorie_chart.copied_from_id: the food a matched name's nutrition was copied from.

Revision ID: 3e7b9c4d2a18
Revises: 9d3f5b2a7c61
Create Date: 2026-12-18 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "3e7b9c4d2a18"
down_revision: str | Sequence[str] | None = "9d3f5b2a7c61"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("TRUNCATE food_unit_portions, eating_tracker, calorie_chart, voice_updates")
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.add_column("calorie_chart", sa.Column("copied_from_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "calorie_chart_copied_from_id_fkey",
        "calorie_chart",
        "calorie_chart",
        ["copied_from_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_table(
        "food_names",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("food_item_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        # No vector index yet: an exact scan is fast at this table's size. Add HNSW when it grows.
        sa.Column("embedding", Vector(1024), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["food_item_id"], ["calorie_chart.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("food_item_id", "name"),
    )
    op.create_index(
        op.f("ix_food_names_food_item_id"), "food_names", ["food_item_id"], unique=False
    )


def downgrade() -> None:
    """Downgrade schema. The vector extension is left installed."""
    op.drop_index(op.f("ix_food_names_food_item_id"), table_name="food_names")
    op.drop_table("food_names")
    op.drop_constraint("calorie_chart_copied_from_id_fkey", "calorie_chart", type_="foreignkey")
    op.drop_column("calorie_chart", "copied_from_id")
