"""Decide with Claude whether a new food name means a food already in the calorie chart."""

import logging
from collections.abc import Mapping, Sequence

from anthropic import APIError
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import Runnable
from pydantic import BaseModel, Field

from app.config import settings

logger = logging.getLogger(__name__)

# Haiku: a narrow yes/no choice among at most 5 candidates.
MODEL = "claude-haiku-5-5"
EFFORT = "medium"
TIMEOUT_SECONDS = 60.0
MAX_TOKENS = 8_000


class FoodMatch(BaseModel):
    food: str = Field(description="The new food name exactly as given.")
    match: str | None = Field(
        description="The candidate name exactly as given that is the same food, or null if none is."
    )


class FoodMatches(BaseModel):
    matches: list[FoodMatch] = Field(description="One entry per new food given, in the same order.")


SYSTEM_PROMPT = """You keep the shared food list of a global food-tracking app free of \
duplicates. Users speak Hindi, English or Hinglish, so a food name may be in any of these, in \
Latin script ("kela", "anda", "chawal") or in Devanagari. Foods can be from any cuisine.

You are given new food names. With each come up to 5 candidates: foods already in the list \
whose names are similar, each as "name (also: other names)". For each new food, say which \
candidate is exactly the same food, or that none is.

Exactly the same food means the same food with the same nutrition, where only the name differs:
- A different language or script: kela and banana, anda and egg, chawal and rice, roti and रोटी.
- Singular or plural: roti and rotiyan, egg and eggs.
- A spelling variant or a synonym: phulka and fulka, chapati and roti, bhindi and okra.

These are different foods, even though the names are close:
- A different variety or dish: dal and dal makhani, rice and brown rice, rice and jeera rice.
- A different preparation: boiled egg and fried egg, egg and omelette, aloo and aloo fry.
- A different ripeness, part or form: kela and kacha kela, chicken breast and chicken thigh.
- A drink made differently: chai (with milk and sugar) and plain tea.

When unsure, answer null: a missed match only costs a new estimate, a wrong one logs the wrong \
nutrition."""


class FoodMatchingError(Exception):
    """Claude could not match foods (misconfiguration, API failure, refusal or gaps)."""


_model: ChatAnthropic | None = None
_matcher: Runnable | None = None


def _get_matcher() -> Runnable:
    global _model, _matcher
    if _matcher is None:
        if not settings.anthropic_api_key:
            raise FoodMatchingError("ANTHROPIC_API_KEY is not configured")
        _model = ChatAnthropic(
            model=MODEL,
            api_key=settings.anthropic_api_key,
            effort=EFFORT,
            max_tokens=MAX_TOKENS,
            timeout=TIMEOUT_SECONDS,
            # Retries 429/5xx/connection errors with backoff (Anthropic SDK default is 2).
            max_retries=2,
            # No server-side refusal fallback: Haiku 5.5 doesn't support one. A refusal leaves
            # no parsed output, which match_foods raises as FoodMatchingError.
        )
        # json_schema = native structured outputs: the reply is validated against the schema.
        _matcher = _model.with_structured_output(
            FoodMatches, method="json_schema", include_raw=True
        )
    return _matcher


async def close_client() -> None:
    global _model, _matcher
    if _model is not None:
        await _model._async_client.close()
    _model = _matcher = None


def _describe(name: str, other_names: Sequence[str]) -> str:
    others = [n for n in other_names if n != name]
    return f"{name} (also: {', '.join(others)})" if others else name


async def match_foods(
    candidates: Mapping[str, Mapping[str, Sequence[str]]],
) -> dict[str, str | None]:
    """For {new name: {candidate: its other names}}, the candidate each new name is, or None.

    Raises FoodMatchingError, also when Claude leaves out a new name.
    """
    listing = "\n\n".join(
        f"New food: {food}\nCandidates:\n"
        + "\n".join(f"- {_describe(c, others)}" for c, others in options.items())
        for food, options in candidates.items()
    )
    messages = [
        SystemMessage(
            content=[
                {"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}
            ]
        ),
        HumanMessage(content=f"<foods>\n{listing}\n</foods>"),
    ]
    try:
        result = await _get_matcher().ainvoke(messages, config={"run_name": "food_matcher"})
    except APIError as e:
        raise FoodMatchingError(str(e)) from e

    matches: FoodMatches | None = result["parsed"]
    if matches is None:
        stop_reason = result["raw"].response_metadata.get("stop_reason")
        raise FoodMatchingError(f"No structured output (stop_reason={stop_reason})") from result[
            "parsing_error"
        ]

    by_food: dict[str, str | None] = {}
    for m in matches.matches:
        if m.food in candidates and m.food not in by_food:
            # A match outside the candidates given is treated as no match.
            by_food[m.food] = m.match if m.match in candidates[m.food] else None
    if len(by_food) < len(candidates):
        # Counts only; food names are user content and stay out of logs.
        raise FoodMatchingError(f"Claude matched {len(by_food)} of {len(candidates)} foods")
    logger.debug(
        "Matched %d of %d foods", sum(v is not None for v in by_food.values()), len(by_food)
    )
    return by_food
