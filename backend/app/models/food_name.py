import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

# voyage-4's default size.
EMBEDDING_DIMENSIONS = 1024


class FoodName(Base):
    """One name for a calorie-chart food, with its embedding, to find the food by meaning.

    Names belong to foods Claude estimated. A food copied from a match is found by its exact
    name, so its name is stored here under the food it was copied from: "chapati" under roti.
    """

    __tablename__ = "food_names"
    __table_args__ = (UniqueConstraint("food_item_id", "name"),)
    __mapper_args__ = {"eager_defaults": True}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    food_item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("calorie_chart.id", ondelete="CASCADE"), index=True
    )
    # Lowercase, single-spaced: "chapati", "phulka", "indian flatbread".
    name: Mapped[str] = mapped_column(String(128))
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
