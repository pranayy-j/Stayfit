import asyncio

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.db import SessionLocal
from app.models import CalorieChartItem, FoodName
from app.services import calorie_chart_seeder, food_embedder, nutrition_estimator
from app.services.calorie_chart_seeder import CalorieChartSeeder, SeedReport
from app.services.nutrition_estimator import FoodNutrition, NutritionEstimationError

OTHER_NAMES = {
    "roti": ["Rotis", "chapati", "phulka"],
    "egg": ["eggs", "anda", "boiled egg"],  # boiled egg is a food of its own
    "boiled egg": ["boiled eggs", "anda"],  # anda is egg's already
}


def nutrition(name: str, kcal: float = 120) -> FoodNutrition:
    return FoodNutrition(
        food_item=name,
        other_names=OTHER_NAMES.get(name, []),
        metric_unit="g",
        calories_per_100=kcal,
        protein_g_per_100=5,
        carbs_g_per_100=20,
        fats_g_per_100=2,
        fibre_g_per_100=1,
        alcohol_g_per_100=0,
    )


@pytest.fixture(autouse=True)
def estimator_calls(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    calls: list[list[str]] = []

    async def fake(foods: list[str]) -> dict[str, FoodNutrition]:
        calls.append(list(foods))
        if "fail" in foods:
            raise NutritionEstimationError("boom")
        return {f: nutrition(f, kcal=400 if f == "odd" else 118) for f in foods}

    async def embed(names: list[str]) -> list[list[float]]:
        return [[1.0] + [0.0] * 1023 for _ in names]

    monkeypatch.setattr(nutrition_estimator, "estimate_nutrition", fake)
    monkeypatch.setattr(food_embedder, "embed_names", embed)
    return calls


def seed(foods: list[str]) -> SeedReport:
    async def run() -> SeedReport:
        engine = create_async_engine(settings.database_url, poolclass=NullPool)
        try:
            async with async_sessionmaker(engine, expire_on_commit=False)() as db:
                return await CalorieChartSeeder(db).seed(foods)
        finally:
            await engine.dispose()

    return asyncio.run(run())


def names_by_food() -> dict[str, set[str]]:
    with SessionLocal() as db:
        rows = db.execute(
            select(CalorieChartItem.food_item, FoodName.name).join(
                CalorieChartItem, CalorieChartItem.id == FoodName.food_item_id
            )
        )
        out: dict[str, set[str]] = {}
        for food, name in rows:
            out.setdefault(food, set()).add(name)
        return out


def test_seeds_foods_with_their_names(estimator_calls: list) -> None:
    report = seed(["roti", "egg", "boiled egg"])

    assert estimator_calls == [["roti", "egg", "boiled egg"]]
    assert report.added == 3
    # boiled egg stays its own food; anda goes to the first food that lists it.
    assert names_by_food() == {
        "roti": {"roti", "rotis", "chapati", "phulka"},
        "egg": {"egg", "eggs", "anda"},
        "boiled egg": {"boiled egg", "boiled eggs"},
    }
    assert report.names_dropped == 2
    with SessionLocal() as db:
        roti = db.scalar(select(CalorieChartItem).where(CalorieChartItem.food_item == "roti"))
    assert (roti.calories_per_100, roti.metric_unit_name, roti.copied_from_id) == (118, "g", None)


def test_batches_of_twenty_and_skips_foods_in_the_chart(estimator_calls: list) -> None:
    foods = [f"food {i}" for i in range(45)]
    seed(foods[:5])
    estimator_calls.clear()

    report = seed(foods)

    assert [len(c) for c in estimator_calls] == [20, 20]
    assert estimator_calls[0][0] == "food 5"
    assert (report.added, report.already_in_chart) == (40, 5)


def test_failed_batch_is_reported_and_the_rest_seeded(
    estimator_calls: list, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(calorie_chart_seeder, "BATCH_SIZE", 2)
    report = seed(["roti", "fail", "egg"])

    assert report.failed == ["roti", "fail"]
    assert report.added == 1
    assert set(names_by_food()) == {"egg"}
