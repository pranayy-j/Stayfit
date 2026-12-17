"""Seed the calorie chart with the foods commonly eaten in India (scripts/common_foods.py).

    uv run python -m scripts.seed_calorie_chart

Writes to the database in the settings (DATABASE_URL), 20 foods per Claude request, committing
each batch. Foods already in the chart are skipped, so a run that stops can be run again.
"""

import asyncio

from app.db import AsyncSessionLocal
from app.services import food_embedder, nutrition_estimator
from app.services.calorie_chart_seeder import CalorieChartSeeder
from scripts.common_foods import COMMON_FOODS


async def main() -> None:
    foods = [food for group in COMMON_FOODS.values() for food in group]
    async with AsyncSessionLocal() as db:
        report = await CalorieChartSeeder(db).seed(
            foods, on_batch=lambda done, total: print(f"{done}/{total} foods", flush=True)
        )
    await nutrition_estimator.close_client()
    await food_embedder.close_client()

    print(f"\nAdded {report.added} foods, {report.already_in_chart} were already in the chart.")
    print(
        f"Names kept: {report.names_kept}; dropped as another food's name: {report.names_dropped}"
    )
    if report.failed:
        print(f"\nFailed ({len(report.failed)}), run again to retry: {', '.join(report.failed)}")


if __name__ == "__main__":
    asyncio.run(main())
