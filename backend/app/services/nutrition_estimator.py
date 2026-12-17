"""Estimate nutrition for foods not yet in the calorie chart, with Claude."""

import logging
from collections.abc import Collection
from typing import Literal

from anthropic import APIError
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import Runnable
from pydantic import BaseModel, Field

from app.config import settings

logger = logging.getLogger(__name__)

MODEL = "claude-sonnet-5-5"
EFFORT = "medium"
# Seeding asks for 20 foods at once, each with its other names: a long reply.
TIMEOUT_SECONDS = 180.0
MAX_TOKENS = 16_000


class FoodNutrition(BaseModel):
    """Typical nutrition of one food, per 100 g or 100 ml as eaten."""

    food_item: str = Field(description="The food name exactly as given.")
    other_names: list[str] = Field(
        description=(
            "Other names for exactly this food, lowercase: in English and in Hindi (Latin "
            "script, with common spellings), each in singular and plural."
        )
    )
    metric_unit: Literal["g", "ml"] = Field(
        description="ml for drinks and other foods measured by volume, g for everything else."
    )
    calories_per_100: float = Field(ge=0, description="kcal per 100 g or 100 ml.")
    protein_g_per_100: float = Field(ge=0, description="Protein in grams per 100 g or 100 ml.")
    carbs_g_per_100: float = Field(ge=0, description="Carbohydrates in grams per 100 g or 100 ml.")
    fats_g_per_100: float = Field(ge=0, description="Fat in grams per 100 g or 100 ml.")
    fibre_g_per_100: float = Field(ge=0, description="Dietary fibre in grams per 100 g or 100 ml.")
    alcohol_g_per_100: float = Field(
        ge=0, description="Alcohol in grams per 100 g or 100 ml; 0 for food without alcohol."
    )

    def chart_values(self) -> dict[str, object]:
        """The calorie_chart columns. Alcohol only checks the calories and isn't stored."""
        return {
            **self.model_dump(exclude={"metric_unit", "other_names", "alcohol_g_per_100"}),
            "metric_unit_name": self.metric_unit,
        }


# Calories may differ from 4 x protein + 4 x carbs + 9 x fats + 7 x alcohol by this much:
# tables count fibre and round differently, but a dropped decimal point is far outside it.
CALORIE_TOLERANCE = 0.2
CALORIE_TOLERANCE_KCAL = 25.0


def implausibility(food: "FoodNutrition") -> str | None:
    """Why a food's numbers can't be right (a dropped decimal point, say), or None."""
    grams = (
        food.protein_g_per_100,
        food.carbs_g_per_100,
        food.fats_g_per_100,
        food.fibre_g_per_100,
        food.alcohol_g_per_100,
    )
    if max(grams) > 100 or sum(grams) - food.fibre_g_per_100 > 105:
        return "more than 100 g of nutrients per 100"
    if food.calories_per_100 > 900:
        return "more than 900 kcal per 100"
    from_parts = (
        4 * food.protein_g_per_100
        + 4 * food.carbs_g_per_100
        + 9 * food.fats_g_per_100
        + 7 * food.alcohol_g_per_100
    )
    allowed = max(CALORIE_TOLERANCE * food.calories_per_100, CALORIE_TOLERANCE_KCAL)
    if abs(food.calories_per_100 - from_parts) > allowed:
        return f"{food.calories_per_100:g} kcal, but the nutrients give {from_parts:.0f} kcal"
    return None


class NutritionEstimates(BaseModel):
    foods: list[FoodNutrition] = Field(description="One entry per food given, in the same order.")


SYSTEM_PROMPT = """You estimate the nutrition of foods for a global food-tracking app. Users \
speak Hindi, English or Hinglish, so a food name may be in any of these, in Latin script \
("aloo paratha", "anda", "pasta", "chicken burger"). Foods can be from any cuisine.

For each food given, return typical values for that food as it is most commonly prepared at \
home in the cuisine it comes from: dal and sabzi as home-cooked Indian food, pasta as home-cooked \
Italian-style pasta. Follow the name when it says otherwise (restaurant, packaged, fried, a \
brand).

For each food
- food_item: the name exactly as given, unchanged.
- other_names: every other name for exactly this food, in lowercase, so it can be found \
when someone calls it something else. Give its names in English and in Hindi written in Latin \
script, with the common spellings of each (phulka, fulka), and the singular and plural of each \
(roti, rotiyan; egg, eggs). For roti: rotis, rotiyan, chapati, chapatis, phulka, phulkas, fulka, \
indian flatbread. Only names that mean this exact food with the same nutrition: never a \
variety, a dish made from it, a different preparation or a different drink (for dal, not dal \
makhani; for egg, not omelette; for chai, not tea).
- metric_unit: ml for drinks and other foods measured by volume (milk, chai, coffee, juice, \
soup); g for everything else, including dal, curries, rice and pasta.
- Nutrition per 100 g or per 100 ml of the food as eaten: cooked, with its usual oil, ghee, \
sugar or milk, not the raw ingredients. Calories in kcal; protein, carbs, fats, fibre and \
alcohol in grams (alcohol 0 unless it is an alcoholic drink).

Use values in line with standard food composition tables such as IFCT and USDA. Calories \
should roughly equal 4 x protein + 4 x carbs + 9 x fats + 7 x alcohol."""


class NutritionEstimationError(Exception):
    """Claude could not estimate nutrition (misconfiguration, API failure, refusal or gaps)."""


_model: ChatAnthropic | None = None
_estimator: Runnable | None = None


def _get_estimator() -> Runnable:
    global _model, _estimator
    if _estimator is None:
        if not settings.anthropic_api_key:
            raise NutritionEstimationError("ANTHROPIC_API_KEY is not configured")
        _model = ChatAnthropic(
            model=MODEL,
            api_key=settings.anthropic_api_key,
            effort=EFFORT,
            max_tokens=MAX_TOKENS,
            timeout=TIMEOUT_SECONDS,
            # Retries 429/5xx/connection errors with backoff (Anthropic SDK default is 2).
            max_retries=2,
            # On a safety decline, the API re-runs the request on a fallback model it picks.
            betas=["server-side-fallback-2026-07-01"],
            model_kwargs={"fallbacks": "default"},
        )
        # json_schema = native structured outputs; Sonnet 5.5 rejects forced tool_choice.
        _estimator = _model.with_structured_output(
            NutritionEstimates, method="json_schema", include_raw=True
        )
    return _estimator


async def close_client() -> None:
    global _model, _estimator
    if _model is not None:
        await _model._async_client.close()
    _model = _estimator = None


async def _ask(foods: Collection[str]) -> dict[str, FoodNutrition]:
    """One request to Claude for the named foods, keyed by food name."""
    listing = "\n".join(f"- {name}" for name in foods)
    messages = [
        SystemMessage(
            content=[
                {"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}
            ]
        ),
        HumanMessage(content=f"<foods>\n{listing}\n</foods>"),
    ]
    try:
        result = await _get_estimator().ainvoke(
            messages, config={"run_name": "nutrition_estimator"}
        )
    except APIError as e:
        raise NutritionEstimationError(str(e)) from e

    estimates: NutritionEstimates | None = result["parsed"]
    if estimates is None:
        stop_reason = result["raw"].response_metadata.get("stop_reason")
        raise NutritionEstimationError(
            f"No structured output (stop_reason={stop_reason})"
        ) from result["parsing_error"]

    by_name = {food.food_item: food for food in estimates.foods if food.food_item in foods}
    if len(by_name) < len(foods):
        # Counts only; food names are user content and stay out of logs.
        raise NutritionEstimationError(
            f"Claude returned estimates for {len(by_name)} of {len(foods)} foods"
        )
    return by_name


async def estimate_nutrition(foods: Collection[str]) -> dict[str, FoodNutrition]:
    """Estimate nutrition for the named foods, keyed by food name.

    A food whose numbers can't be right (see implausibility) is asked for once more.
    Raises NutritionEstimationError, also when Claude leaves out any food or a food's numbers
    are still wrong after that.
    """
    by_name = await _ask(foods)
    wrong = [name for name, food in by_name.items() if implausibility(food)]
    if wrong:
        logger.warning("Re-asking for %d of %d estimates that don't add up", len(wrong), len(foods))
        by_name.update(await _ask(wrong))
        still_wrong = [name for name in wrong if implausibility(by_name[name])]
        if still_wrong:
            raise NutritionEstimationError(
                f"{len(still_wrong)} of {len(foods)} estimates still don't add up"
            )
    logger.debug("Estimated nutrition for %d foods", len(by_name))
    return by_name
