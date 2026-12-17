import asyncio

import pytest
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from app.services import nutrition_estimator
from app.services.nutrition_estimator import (
    FoodNutrition,
    NutritionEstimates,
    NutritionEstimationError,
    implausibility,
)


@pytest.fixture(autouse=True)
def _reset() -> None:
    yield
    asyncio.run(nutrition_estimator.close_client())


def stub_claude(monkeypatch: pytest.MonkeyPatch, result: dict) -> list:
    """Replace the structured-output runnable; returns the messages it was sent."""
    seen: list = []

    def fake(messages: list) -> dict:
        seen.append(messages)
        return result

    monkeypatch.setattr(nutrition_estimator, "_get_estimator", lambda: RunnableLambda(fake))
    return seen


def estimate(name: str) -> dict:
    return {
        "food_item": name,
        "other_names": ["chapati", "phulka"],
        "metric_unit": "g",
        "calories_per_100": 297,
        "protein_g_per_100": 9.8,
        "carbs_g_per_100": 46,
        "fats_g_per_100": 7.5,
        "fibre_g_per_100": 9,
        "alcohol_g_per_100": 0,
    }


def parsed(*names: str) -> dict:
    estimates = NutritionEstimates.model_validate({"foods": [estimate(n) for n in names]})
    return {"parsed": estimates, "raw": AIMessage(""), "parsing_error": None}


def test_returns_estimates_by_name(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = stub_claude(monkeypatch, parsed("roti", "dal"))
    result = asyncio.run(nutrition_estimator.estimate_nutrition(["roti", "dal"]))
    assert set(result) == {"roti", "dal"}
    assert result["roti"].calories_per_100 == 297
    system, human = seen[0]
    assert "per 100 g or per 100 ml" in system.content[0]["text"]
    assert "for chai, not tea" in system.content[0]["text"]
    assert result["roti"].other_names == ["chapati", "phulka"]
    assert "- roti\n- dal" in human.content


def test_extra_foods_are_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    stub_claude(monkeypatch, parsed("roti", "ghee"))
    result = asyncio.run(nutrition_estimator.estimate_nutrition(["roti"]))
    assert set(result) == {"roti"}


def test_missing_food_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    stub_claude(monkeypatch, parsed("roti"))
    with pytest.raises(NutritionEstimationError, match="1 of 2 foods"):
        asyncio.run(nutrition_estimator.estimate_nutrition(["roti", "dal"]))


def test_refusal_or_unparseable_output_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = AIMessage("", response_metadata={"stop_reason": "refusal"})
    stub_claude(monkeypatch, {"parsed": None, "raw": raw, "parsing_error": ValueError("bad")})
    with pytest.raises(NutritionEstimationError, match="refusal"):
        asyncio.run(nutrition_estimator.estimate_nutrition(["roti"]))


def test_negative_values_are_rejected() -> None:
    with pytest.raises(ValueError):
        NutritionEstimates.model_validate({"foods": [{**estimate("roti"), "calories_per_100": -1}]})


def food(**values: float) -> FoodNutrition:
    return FoodNutrition.model_validate({**estimate("roti"), **values})


def test_numbers_that_add_up_are_plausible() -> None:
    assert implausibility(food()) is None
    # Beer: almost no macros, its calories come from alcohol.
    beer = food(
        calories_per_100=43,
        protein_g_per_100=0.5,
        carbs_g_per_100=3.6,
        fats_g_per_100=0,
        fibre_g_per_100=0,
        alcohol_g_per_100=3.9,
    )
    assert implausibility(beer) is None


@pytest.mark.parametrize(
    ("values", "reason"),
    [
        ({"fats_g_per_100": 3300}, "more than 100 g"),  # 3.3 with its decimal point dropped
        ({"calories_per_100": 2970}, "more than 900 kcal"),
        ({"calories_per_100": 690}, "690 kcal, but the nutrients give 291 kcal"),
    ],
)
def test_numbers_that_cant_be_right(values: dict, reason: str) -> None:
    assert reason in implausibility(food(**values))


def test_a_wrong_estimate_is_asked_for_once_more(monkeypatch: pytest.MonkeyPatch) -> None:
    replies = [
        [estimate("roti") | {"fats_g_per_100": 75}, estimate("dal")],
        [estimate("roti")],
    ]
    seen: list = []

    def fake(messages: list) -> dict:
        seen.append(messages[1].content)
        foods = NutritionEstimates.model_validate({"foods": replies[len(seen) - 1]})
        return {"parsed": foods, "raw": AIMessage(""), "parsing_error": None}

    monkeypatch.setattr(nutrition_estimator, "_get_estimator", lambda: RunnableLambda(fake))
    result = asyncio.run(nutrition_estimator.estimate_nutrition(["roti", "dal"]))

    assert result["roti"].fats_g_per_100 == 7.5
    assert seen[1] == "<foods>\n- roti\n</foods>"


def test_still_wrong_after_asking_again_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    roti = estimate("roti") | {"fats_g_per_100": 75}
    bad = {"parsed": NutritionEstimates.model_validate({"foods": [roti]}), "raw": AIMessage("")}
    bad["parsing_error"] = None
    monkeypatch.setattr(
        nutrition_estimator, "_get_estimator", lambda: RunnableLambda(lambda _: bad)
    )
    with pytest.raises(NutritionEstimationError, match="1 of 1 estimates still don't add up"):
        asyncio.run(nutrition_estimator.estimate_nutrition(["roti"]))
