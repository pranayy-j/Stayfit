"""everyday units: fixed amounts per unit, aliases, per-food portions

Starts the food data over: every voice update, eating log and calorie-chart food is deleted
(users and their sign-ins stay). Then:
- everyday_units: standard units. A utensil (katori, spoon, glass, cup) holds a fixed ml of a
  liquid and a fixed g of a solid; a count unit's amount depends on the food; a plate is
  estimated every time. Seeded below.
- everyday_unit_aliases: how people say each unit ("badi katori", "big bowl"). Seeded below.
- food_unit_portions: g or ml of one food in one count unit (roti per piece).
- calorie_chart loses its single everyday unit; eating_tracker keeps the quantity and unit
  exactly as said, plus the standard unit they resolved to.

Revision ID: 9d3f5b2a7c61
Revises: 4acb690624ec
Create Date: 2026-12-18 12:00:00.000000

"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "9d3f5b2a7c61"
down_revision: str | Sequence[str] | None = "4acb690624ec"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# name: (kind, ml of a liquid, g of a solid)
UNITS: dict[str, tuple[str, float | None, float | None]] = {
    "small katori": ("utensil", 100, 80),
    "katori": ("utensil", 150, 120),
    "large katori": ("utensil", 250, 200),
    "teaspoon": ("utensil", 5, 5),
    "spoon": ("utensil", 10, 10),
    "tablespoon": ("utensil", 15, 15),
    "small glass": ("utensil", 150, 150),
    "glass": ("utensil", 250, 250),
    "large glass": ("utensil", 350, 350),
    "cup": ("utensil", 150, 150),
    "mug": ("utensil", 300, 300),
    "piece": ("count", None, None),
    "slice": ("count", None, None),
    "scoop": ("count", None, None),
    "plate": ("always_estimate", None, None),
}

# unit name: other ways of saying it. Each unit's own name is an alias too.
ALIASES: dict[str, list[str]] = {
    "small katori": [
        "small bowl",
        "chhoti katori",
        "choti katori",
        "chhota bowl",
        "chota bowl",
        "chhoti bowl",
        "choti bowl",
    ],
    "katori": ["bowl", "katoris", "katoriyan", "bowls", "kathori"],
    "large katori": [
        "big katori",
        "badi katori",
        "bada katori",
        "big bowl",
        "large bowl",
        "bada bowl",
        "badi bowl",
    ],
    "teaspoon": [
        "tea spoon",
        "tsp",
        "small spoon",
        "chhota chammach",
        "chota chammach",
        "chhoti chammach",
        "choti chammach",
        "chai ka chammach",
    ],
    "spoon": ["chammach", "chamach", "chamcha", "spoons"],
    "tablespoon": [
        "table spoon",
        "tbsp",
        "big spoon",
        "large spoon",
        "bada chammach",
        "badi chammach",
    ],
    "small glass": [
        "chhota glass",
        "chota glass",
        "chhota gilas",
        "chota gilas",
        "chhote glass",
        "chote glass",
    ],
    "glass": ["gilas", "gilaas", "glasses"],
    "large glass": ["big glass", "bada glass", "bada gilas", "bade glass", "badi glass"],
    "cup": ["cups", "chai cup", "pyala", "pyali"],
    "mug": ["mugs"],
    "piece": ["pieces", "pc", "pcs", "nos", "number"],
    "slice": ["slices"],
    "scoop": ["scoops"],
    "plate": ["plates"],
}


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("TRUNCATE eating_tracker, calorie_chart, voice_updates")

    op.drop_column("calorie_chart", "everyday_unit_name")
    op.drop_column("calorie_chart", "grams_per_everyday_unit")

    units = op.create_table(
        "everyday_units",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("ml_per_unit", sa.Numeric(precision=8, scale=2), nullable=True),
        sa.Column("grams_per_unit", sa.Numeric(precision=8, scale=2), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('utensil', 'count', 'always_estimate')", name="ck_everyday_units_kind"
        ),
        sa.CheckConstraint(
            "(kind = 'utensil') = (ml_per_unit IS NOT NULL AND grams_per_unit IS NOT NULL)"
            " AND (kind = 'utensil' OR (ml_per_unit IS NULL AND grams_per_unit IS NULL))",
            name="ck_everyday_units_amounts",
        ),
        sa.CheckConstraint(
            "ml_per_unit > 0 AND grams_per_unit > 0", name="ck_everyday_units_positive"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    aliases = op.create_table(
        "everyday_unit_aliases",
        sa.Column("alias", sa.String(length=64), nullable=False),
        sa.Column("unit_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["unit_id"], ["everyday_units.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("alias"),
    )
    op.create_index(
        op.f("ix_everyday_unit_aliases_unit_id"),
        "everyday_unit_aliases",
        ["unit_id"],
        unique=False,
    )
    op.create_table(
        "food_unit_portions",
        sa.Column("food_item_id", sa.Uuid(), nullable=False),
        sa.Column("unit_id", sa.Uuid(), nullable=False),
        sa.Column("amount_per_unit", sa.Numeric(precision=8, scale=2), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("amount_per_unit > 0", name="ck_food_unit_portions_amount"),
        sa.ForeignKeyConstraint(["food_item_id"], ["calorie_chart.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["unit_id"], ["everyday_units.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("food_item_id", "unit_id"),
    )
    op.create_index(
        op.f("ix_food_unit_portions_unit_id"), "food_unit_portions", ["unit_id"], unique=False
    )

    op.alter_column("eating_tracker", "everyday_quantity", new_column_name="quantity")
    op.alter_column(
        "eating_tracker",
        "everyday_unit",
        new_column_name="unit",
        type_=sa.String(length=64),
        existing_type=sa.String(length=32),
    )
    op.add_column("eating_tracker", sa.Column("unit_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "eating_tracker_unit_id_fkey",
        "eating_tracker",
        "everyday_units",
        ["unit_id"],
        ["id"],
        ondelete="SET NULL",
    )

    ids = {name: uuid.uuid4() for name in UNITS}
    op.bulk_insert(
        units,
        [
            {"id": ids[name], "name": name, "kind": kind, "ml_per_unit": ml, "grams_per_unit": g}
            for name, (kind, ml, g) in UNITS.items()
        ],
    )
    op.bulk_insert(
        aliases,
        [
            {"alias": alias, "unit_id": ids[name]}
            for name, others in ALIASES.items()
            for alias in [name, *others]
        ],
    )


def downgrade() -> None:
    """Downgrade schema. Food data is deleted again; it can't be put back."""
    op.execute("TRUNCATE food_unit_portions, eating_tracker, calorie_chart, voice_updates")
    op.drop_constraint("eating_tracker_unit_id_fkey", "eating_tracker", type_="foreignkey")
    op.drop_column("eating_tracker", "unit_id")
    op.alter_column(
        "eating_tracker",
        "unit",
        new_column_name="everyday_unit",
        type_=sa.String(length=32),
        existing_type=sa.String(length=64),
    )
    op.alter_column("eating_tracker", "quantity", new_column_name="everyday_quantity")
    op.drop_index(op.f("ix_food_unit_portions_unit_id"), table_name="food_unit_portions")
    op.drop_table("food_unit_portions")
    op.drop_index(op.f("ix_everyday_unit_aliases_unit_id"), table_name="everyday_unit_aliases")
    op.drop_table("everyday_unit_aliases")
    op.drop_table("everyday_units")
    op.add_column(
        "calorie_chart",
        sa.Column("everyday_unit_name", sa.String(length=32), nullable=False),
    )
    op.add_column(
        "calorie_chart",
        sa.Column("grams_per_everyday_unit", sa.Numeric(precision=8, scale=2), nullable=False),
    )
