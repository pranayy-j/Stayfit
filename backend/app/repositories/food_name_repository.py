import uuid
from collections.abc import Collection, Mapping, Sequence

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CalorieChartItem, FoodName


class FoodNameRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def nearest_foods(self, embedding: Sequence[float], limit: int) -> list[CalorieChartItem]:
        """The `limit` foods with a name closest to `embedding` (cosine), closest first."""
        distance = func.min(FoodName.embedding.cosine_distance(embedding)).label("distance")
        closest = (
            select(FoodName.food_item_id, distance)
            .group_by(FoodName.food_item_id)
            .order_by(distance)
            .limit(limit)
            .subquery()
        )
        result = await self.db.scalars(
            select(CalorieChartItem)
            .join(closest, closest.c.food_item_id == CalorieChartItem.id)
            .order_by(closest.c.distance)
        )
        return list(result)

    async def names_of(self, food_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, list[str]]:
        """Each food's stored names, in the order they were added."""
        result = await self.db.execute(
            select(FoodName.food_item_id, FoodName.name)
            .where(FoodName.food_item_id.in_(food_ids))
            .order_by(FoodName.created_at, FoodName.name)
        )
        names: dict[uuid.UUID, list[str]] = {}
        for food_id, name in result:
            names.setdefault(food_id, []).append(name)
        return names

    async def get_all_names(self) -> set[str]:
        """Every name kept for any food."""
        return set(await self.db.scalars(select(FoodName.name).distinct()))

    async def add_missing(self, rows: Sequence[Mapping[str, object]]) -> None:
        """Insert names, skipping any a food already has."""
        if rows:
            await self.db.execute(
                insert(FoodName).on_conflict_do_nothing(index_elements=["food_item_id", "name"]),
                list(rows),
            )
