import uuid
from collections.abc import Collection, Mapping, Sequence

from sqlalchemy import Uuid, literal, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CalorieChartItem, EverydayUnit, FoodUnitPortion


class FoodUnitPortionRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_amounts(self, pairs: Collection[tuple[str, str]]) -> dict[tuple[str, str], float]:
        """Amount per unit by (food name, unit name). Unknown pairs are left out."""
        if not pairs:
            return {}
        result = await self.db.execute(
            select(CalorieChartItem.food_item, EverydayUnit.name, FoodUnitPortion.amount_per_unit)
            .join(CalorieChartItem, CalorieChartItem.id == FoodUnitPortion.food_item_id)
            .join(EverydayUnit, EverydayUnit.id == FoodUnitPortion.unit_id)
            .where(tuple_(CalorieChartItem.food_item, EverydayUnit.name).in_(list(pairs)))
        )
        return {(food, unit): amount for food, unit, amount in result}

    async def add_missing(self, rows: Sequence[Mapping[str, uuid.UUID | float]]) -> None:
        """Insert portions, skipping any pair another request inserted first."""
        if rows:
            await self.db.execute(
                insert(FoodUnitPortion).on_conflict_do_nothing(
                    index_elements=["food_item_id", "unit_id"]
                ),
                list(rows),
            )

    async def copy_all(self, source_id: uuid.UUID, target_id: uuid.UUID) -> None:
        """Give `target_id` every portion `source_id` has, skipping any it already has."""
        await self.db.execute(
            insert(FoodUnitPortion)
            .from_select(
                ["food_item_id", "unit_id", "amount_per_unit"],
                select(
                    literal(target_id, type_=Uuid),
                    FoodUnitPortion.unit_id,
                    FoodUnitPortion.amount_per_unit,
                ).where(FoodUnitPortion.food_item_id == source_id),
            )
            .on_conflict_do_nothing(index_elements=["food_item_id", "unit_id"])
        )
