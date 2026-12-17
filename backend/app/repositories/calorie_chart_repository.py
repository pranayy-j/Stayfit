from collections.abc import Collection, Mapping, Sequence

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CalorieChartItem


class CalorieChartRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_by_names(self, names: Collection[str]) -> dict[str, CalorieChartItem]:
        """Foods by exact chart name, keyed by name. Unknown names are left out."""
        result = await self.db.scalars(
            select(CalorieChartItem).where(CalorieChartItem.food_item.in_(names))
        )
        return {food.food_item: food for food in result}

    async def get_all_names(self) -> set[str]:
        return set(await self.db.scalars(select(CalorieChartItem.food_item)))

    async def add_missing(self, rows: Sequence[Mapping[str, object]]) -> None:
        """Insert foods, skipping any name another request inserted first."""
        if not rows:
            return
        await self.db.execute(
            insert(CalorieChartItem).on_conflict_do_nothing(index_elements=["food_item"]),
            list(rows),
        )
