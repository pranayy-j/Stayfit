import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class FoodUnitPortion(Base):
    """How much of one food one count unit holds, e.g. 1 piece of roti = 30 g."""

    __tablename__ = "food_unit_portions"
    __table_args__ = (CheckConstraint("amount_per_unit > 0", name="ck_food_unit_portions_amount"),)

    food_item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("calorie_chart.id", ondelete="CASCADE"), primary_key=True
    )
    unit_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("everyday_units.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    # In the food's chart unit: grams for solids, ml for liquids.
    amount_per_unit: Mapped[float] = mapped_column(Numeric(8, 2, asdecimal=False))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
