"""Extract food items, quantities and time references from a transcript with Claude."""

import logging
from typing import Literal

from anthropic import APIError
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import Runnable
from pydantic import BaseModel, Field

from app.config import settings
from app.services.meal_time import TimeReference

logger = logging.getLogger(__name__)

# Sonnet: amounts and units must be read precisely ("badi katori", "dedh roti"), so accuracy
# matters more here than the speed and price Haiku would give.
MODEL = "claude-sonnet-5-5"
EFFORT = "medium"
TIMEOUT_SECONDS = 60.0
MAX_TOKENS = 16_000


# Weight and volume measures a user may say; app.services.portions converts them to g or ml.
MetricUnit = Literal["mg", "g", "kg", "ml", "l", "oz", "lb", "fl oz"]


class ExtractedFoodItem(BaseModel):
    """One food or drink the speaker consumed (or will consume)."""

    name: str = Field(description="Food or drink name, keeping any named variety.")
    canonical_name: str = Field(
        description="The same name in lowercase and singular, with no other change."
    )
    quantity: float = Field(
        gt=0, description="The amount as said, as a number: 2 for 'do roti', 0.5 for 'aadhi'."
    )
    unit: str = Field(
        description=(
            "The unit exactly as said, lowercase, with any size word: 'badi katori', "
            "'chammach', 'glass', 'g', 'kg'. piece for a bare count."
        )
    )
    metric_unit: MetricUnit | None = Field(
        description="The unit's code when it is a weight or volume measure; null otherwise."
    )
    quantity_is_default: bool = Field(
        description="True when no quantity was said and one natural serving was assumed."
    )
    time: TimeReference
    food_recognized: bool = Field(
        description=(
            "False when the name is not a food, dish or drink you recognise, e.g. a garbled or "
            "made-up word like 'hcikuje'. Still list such a word as an item, name as said."
        )
    )
    quantity_understood: bool = Field(
        description=(
            "False only when a quantity was said but cannot be interpreted even roughly. "
            "An assumed default serving (nothing said) counts as understood."
        )
    )
    time_understood: bool = Field(
        description=(
            "False only when a time was said but cannot be interpreted even roughly. "
            "An assumed kind=now (nothing said) counts as understood."
        )
    )


class FoodExtraction(BaseModel):
    items: list[ExtractedFoodItem] = Field(
        description="Every specific food or drink item. Empty if no specific food is named."
    )


SYSTEM_PROMPT = """You extract what a person ate or drank from a short voice note transcript. \
Transcripts are often Hinglish (Hindi and English mixed, in Latin script). Only extract the \
speaker's own eating, past, present or future. Ignore food eaten by relatives, friends, family \
or anyone else mentioned.

For each item answer three questions: what the food item is, how much was consumed, and when it \
was consumed.

Items
- Each food or drink is its own item. "kheer ke sath do rotia aur dal" gives kheer, roti and dal.
- A common combined dish said as one name with one amount is one item: "ek plate rajma chawal" \
gives 1 plate rajma chawal; likewise chole bhature, pav bhaji, dal chawal. Split when the foods \
are joined by "aur", "ke sath" or "with", or each has its own amount: "ek katori rajma aur do \
katori chawal" gives rajma 1 katori and chawal 2 katori. Foods listed one after another that \
are not one known dish are separate items even with no joining word: "maine kheer roti papad \
khaya" gives kheer, roti and papad.
- A named variety is kept. "dal makhani" stays dal makhani, and plain "dal" stays dal.
- canonical_name is the name in lowercase and singular: "Rotia" -> roti, "Boiled Eggs" -> \
boiled egg. Change nothing else: do not translate, correct or swap in a synonym ("chapati" \
stays chapati).
- If the speaker corrects themselves, the last version wins. "2 roti... nahi, 3 roti" gives 3.
- If no specific food is named (only a vague category like "kuch khaya", "snacks khaye"), \
return no items.

Quantity
- Report the amount exactly as said: quantity is the number and unit is the unit word as said, \
in lowercase. Never convert between units and never estimate grams.
- A size word stays part of the unit: "ek badi katori dal" is quantity 1, unit "badi katori"; \
"2 chhote glass lassi" is quantity 2, unit "chhote glass".
- Number words become numbers: ek 1, do 2, teen 3, aadha or half 0.5, dedh 1.5, dhai 2.5, \
sawa 1.25, paune 0.75 of the next whole number.
- A count with no unit word ("do rotia", "3 eggs") has unit piece.
- metric_unit: when the unit is a weight or volume measure (grams, gm, kilo, ml, litre, ounces, \
pounds, fluid ounces), its code (g, kg, ml, l, oz, lb, fl oz, mg). Null for every other unit.
- If no quantity is said, assume quantity 1 of the one everyday unit that makes most sense for \
that food and set quantity_is_default: "had egg" is 1 piece, "subah dal khai thi" is 1 katori, \
"chai pi" is 1 cup.

Time
Do not compute dates or times. Report only what was said, per item, in the time fields:
- A clock time was said ("1 baje", "at 9"): kind=clock with the hour and minute as said.
- A relative time was said ("aadha ghanta pehele", "2 hours ago"): kind=relative with minutes.
- Only a meal word was said: kind=meal. Meal words: early morning, bed tea, subah subah -> \
early_morning_snack; breakfast, subah, subah ka nashta -> breakfast; brunch -> brunch; lunch, \
din, din ka khana, dopahar -> lunch; hi-tea, snacks, shaam, shaam ki chai -> evening_snack; \
dinner, raat, raat ka khana -> dinner; late night, midnight snack -> late_night_snack. Also set \
meal when a meal word comes with a clock time.
- "now", "abhi", "about to", or nothing said: kind=now.
- Day words: aaj is days_ago=0, kal with past tense is 1, parso is 2; otherwise null.
- A time said once applies to every item it covers.

Example: "1 katori kheer ke sath do rotia aur dal aaj lunch me khae" gives kheer 1 katori, \
roti 2 piece, dal 1 katori (quantity_is_default), each with kind=meal, meal=lunch, days_ago=0."""


class ExtractionError(Exception):
    """Claude could not extract food items (misconfiguration, API failure or refusal)."""


_model: ChatAnthropic | None = None
_extractor: Runnable | None = None


def _get_extractor() -> Runnable:
    global _model, _extractor
    if _extractor is None:
        if not settings.anthropic_api_key:
            raise ExtractionError("ANTHROPIC_API_KEY is not configured")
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
        _extractor = _model.with_structured_output(
            FoodExtraction, method="json_schema", include_raw=True
        )
    return _extractor


async def close_client() -> None:
    global _model, _extractor
    if _model is not None:
        await _model._async_client.close()
    _model = _extractor = None


async def extract_food_items(transcript: str) -> list[ExtractedFoodItem]:
    """Ask Claude for the food items in the transcript. Raises ExtractionError."""
    messages = [
        SystemMessage(
            content=[
                {"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}
            ]
        ),
        HumanMessage(content=f"<transcript>\n{transcript}\n</transcript>"),
    ]
    try:
        result = await _get_extractor().ainvoke(messages, config={"run_name": "food_extractor"})
    except APIError as e:
        raise ExtractionError(str(e)) from e

    extraction: FoodExtraction | None = result["parsed"]
    if extraction is None:
        stop_reason = result["raw"].response_metadata.get("stop_reason")
        raise ExtractionError(f"No structured output (stop_reason={stop_reason})") from result[
            "parsing_error"
        ]
    logger.debug("Extracted %d food items", len(extraction.items))
    return extraction.items
