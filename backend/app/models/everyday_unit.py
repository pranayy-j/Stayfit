import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

# utensil: holds a fixed amount whatever the food (katori, spoon, glass, cup).
# count: the amount depends on the food, learned once per food (piece, slice, scoop).
# always_estimate: varies too much to store; estimated every time it is said (plate).
UNIT_KINDS = ("utensil", "count", "always_estimate")


class EverydayUnit(Base):
    """One standard everyday unit, e.g. "large katori". Shared by all users."""

    __tablename__ = "everyday_units"
    __table_args__ = (
        CheckConstraint(
            f"kind IN ({', '.join(repr(k) for k in UNIT_KINDS)})", name="ck_everyday_units_kind"
        ),
        # A utensil holds both amounts; other kinds hold neither.
        CheckConstraint(
            "(kind = 'utensil') = (ml_per_unit IS NOT NULL AND grams_per_unit IS NOT NULL)"
            " AND (kind = 'utensil' OR (ml_per_unit IS NULL AND grams_per_unit IS NULL))",
            name="ck_everyday_units_amounts",
        ),
        CheckConstraint(
            "ml_per_unit > 0 AND grams_per_unit > 0", name="ck_everyday_units_positive"
        ),
    )
    __mapper_args__ = {"eager_defaults": True}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Lowercase standard name; the size comes first ("small katori").
    name: Mapped[str] = mapped_column(String(64), unique=True)
    kind: Mapped[str] = mapped_column(String(16))
    # For utensils: ml of a liquid and grams of a solid in one unit.
    ml_per_unit: Mapped[float | None] = mapped_column(Numeric(8, 2, asdecimal=False))
    grams_per_unit: Mapped[float | None] = mapped_column(Numeric(8, 2, asdecimal=False))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class EverydayUnitAlias(Base):
    """A way people say a unit, e.g. "badi katori" or "big bowl" for large katori."""

    __tablename__ = "everyday_unit_aliases"

    # Lowercase, single-spaced; the lookup key.
    alias: Mapped[str] = mapped_column(String(64), primary_key=True)
    unit_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("everyday_units.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
