"""Seed the calorie chart with common foods: nutrition and names from Claude, embeddings from
Voyage, the same way a food said for the first time is added."""

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.calorie_chart_repository import CalorieChartRepository
from app.repositories.food_name_repository import FoodNameRepository
from app.services import food_embedder, nutrition_estimator
from app.services.food_embedder import EmbeddingError
from app.services.food_names import clean_names
from app.services.nutrition_estimator import NutritionEstimationError

logger = logging.getLogger(__name__)

# Foods per Claude request: small enough that each gets Claude's full attention.
BATCH_SIZE = 20


@dataclass
class SeedReport:
    added: int = 0
    already_in_chart: int = 0
    names_kept: int = 0
    # Other names dropped because another food has that name.
    names_dropped: int = 0
    # Foods whose batch failed; running the seed again retries them.
    failed: list[str] = field(default_factory=list)


class CalorieChartSeeder:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.chart = CalorieChartRepository(db)
        self.names = FoodNameRepository(db)

    async def seed(
        self,
        foods: Sequence[str],
        on_batch: Callable[[int, int], None] | None = None,
    ) -> SeedReport:
        """Add each food not already in the chart, BATCH_SIZE at a time, committing each batch.

        A name belongs to one food: an other name that is already another food's name is
        dropped, so the closest-name search doesn't confuse the two. A failed batch is
        reported and skipped. on_batch(done, total) is called after each batch.
        """
        report = SeedReport()
        foods = list(dict.fromkeys(foods))
        in_chart = await self.chart.get_all_names()
        taken = in_chart | await self.names.get_all_names() | set(foods)
        # End the read-only transaction so no DB connection is held during the AI calls.
        await self.db.rollback()
        todo = [f for f in foods if f not in in_chart]
        report.already_in_chart = len(foods) - len(todo)
        for start in range(0, len(todo), BATCH_SIZE):
            batch = todo[start : start + BATCH_SIZE]
            try:
                await self._seed_batch(batch, taken, report)
            except (NutritionEstimationError, EmbeddingError) as e:
                await self.db.rollback()
                logger.warning("Seed batch of %d failed: %s", len(batch), type(e).__name__)
                report.failed.extend(batch)
            if on_batch:
                on_batch(min(start + BATCH_SIZE, len(todo)), len(todo))
        return report

    async def _seed_batch(self, batch: list[str], taken: set[str], report: SeedReport) -> None:
        estimates = await nutrition_estimator.estimate_nutrition(batch)
        to_keep: list[tuple[str, str]] = []
        for food in batch:
            own, *others = clean_names(food, estimates[food].other_names)
            kept = [n for n in others if n not in taken]
            report.names_dropped += len(others) - len(kept)
            taken.update(kept)
            to_keep += [(food, n) for n in [own, *kept]]
        embeddings = await food_embedder.embed_names([name for _, name in to_keep])

        await self.chart.add_missing([estimate.chart_values() for estimate in estimates.values()])
        ids = {name: food.id for name, food in (await self.chart.get_by_names(batch)).items()}
        await self.names.add_missing(
            [
                {"food_item_id": ids[food], "name": name, "embedding": embedding}
                for (food, name), embedding in zip(to_keep, embeddings, strict=True)
            ]
        )
        await self.db.commit()
        report.added += len(batch)
        report.names_kept += len(to_keep)
