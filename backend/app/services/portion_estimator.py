"""Estimate how much of a food one count unit or plate holds, with Claude."""

import logging
from collections.abc import Collection

from anthropic import APIError
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import Runnable
from pydantic import BaseModel, Field

from app.config import settings
from app.services.portions import ChartUnit

logger = logging.getLogger(__name__)

MODEL = "claude-sonnet-5-5"
EFFORT = "medium"
TIMEOUT_SECONDS = 60.0
MAX_TOKENS = 16_000

# (food name, g or ml, unit name)
PortionQuestion = tuple[str, ChartUnit, str]


class Portion(BaseModel):
    food: str = Field(description="The food exactly as given.")
    unit: str = Field(description="The unit exactly as given.")
    amount_per_unit: float = Field(
        gt=0, description="Grams (food measured in g) or ml (in ml) of the food in one unit."
    )


class Portions(BaseModel):
    portions: list[Portion] = Field(description="One entry per food and unit given, in order.")


SYSTEM_PROMPT = """You estimate how much of a food one everyday unit holds, for a global \
food-tracking app. Users speak Hindi, English or Hinglish, so a food name may be in any of \
these, in Latin script. Foods can be from any cuisine.

For each food and unit given, return amount_per_unit: how many grams of the food one unit \
holds when the food is measured in g, or how many ml when it is measured in ml. Use the food \
as it is most commonly made and served at home in the cuisine it comes from, cooked and ready \
to eat, unless the name says otherwise. For example: 1 piece of roti is about 30 g, 1 piece of \
boiled egg about 50 g, 1 slice of bread about 25 g, 1 scoop of whey protein about 30 g, 1 \
plate of poha about 150 g."""


class PortionEstimationError(Exception):
    """Claude could not estimate portions (misconfiguration, API failure, refusal or gaps)."""


_model: ChatAnthropic | None = None
_estimator: Runnable | None = None


def _get_estimator() -> Runnable:
    global _model, _estimator
    if _estimator is None:
        if not settings.anthropic_api_key:
            raise PortionEstimationError("ANTHROPIC_API_KEY is not configured")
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
        _estimator = _model.with_structured_output(Portions, method="json_schema", include_raw=True)
    return _estimator


async def close_client() -> None:
    global _model, _estimator
    if _model is not None:
        await _model._async_client.close()
    _model = _estimator = None


async def estimate_portions(
    questions: Collection[PortionQuestion],
) -> dict[tuple[str, str], float]:
    """Amount per unit for each (food, g or ml, unit), keyed by (food, unit).

    Raises PortionEstimationError, also when Claude leaves out any question.
    """
    listing = "\n".join(
        f"- food: {food} (measured in {chart_unit}); unit: {unit}"
        for food, chart_unit, unit in questions
    )
    messages = [
        SystemMessage(
            content=[
                {"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}
            ]
        ),
        HumanMessage(content=f"<portions>\n{listing}\n</portions>"),
    ]
    try:
        result = await _get_estimator().ainvoke(messages, config={"run_name": "portion_estimator"})
    except APIError as e:
        raise PortionEstimationError(str(e)) from e

    portions: Portions | None = result["parsed"]
    if portions is None:
        stop_reason = result["raw"].response_metadata.get("stop_reason")
        raise PortionEstimationError(
            f"No structured output (stop_reason={stop_reason})"
        ) from result["parsing_error"]

    wanted = {(food, unit) for food, _, unit in questions}
    amounts = {
        (p.food, p.unit): p.amount_per_unit for p in portions.portions if (p.food, p.unit) in wanted
    }
    if len(amounts) < len(wanted):
        # Counts only; food names are user content and stay out of logs.
        raise PortionEstimationError(f"Claude returned {len(amounts)} of {len(wanted)} portions")
    logger.debug("Estimated %d portions", len(amounts))
    return amounts
