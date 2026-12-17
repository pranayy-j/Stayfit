"""Match a unit phrase nobody has said before to a standard everyday unit, with Claude."""

import logging
from collections.abc import Collection, Mapping, Sequence
from typing import Literal

from anthropic import APIError
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import Runnable
from pydantic import BaseModel, Field

from app.config import settings
from app.services.portions import UnitInfo

logger = logging.getLogger(__name__)

# Haiku: a narrow choice among about 15 standard units, like the food matcher. Rarely called,
# since every match is kept as an alias.
MODEL = "claude-haiku-5-5"
EFFORT = "medium"
TIMEOUT_SECONDS = 60.0
MAX_TOKENS = 16_000


class NewUnit(BaseModel):
    """A standard unit to add, when no existing one means the same."""

    name: str = Field(description="Lowercase, singular English name, size word first.")
    kind: Literal["utensil", "count", "always_estimate"]
    ml_per_unit: float | None = Field(
        gt=0, description="utensil only: ml of a liquid it holds. Null for other kinds."
    )
    grams_per_unit: float | None = Field(
        gt=0, description="utensil only: grams of a solid it holds. Null for other kinds."
    )


class AliasMatch(BaseModel):
    alias: str = Field(description="The unit phrase exactly as given.")
    unit_name: str = Field(
        description="The standard unit it means: an existing unit's name, or new_unit's name."
    )
    new_unit: NewUnit | None = Field(
        description="Only when no existing standard unit means the same; null otherwise."
    )


class AliasMatches(BaseModel):
    matches: list[AliasMatch] = Field(description="One entry per phrase given, in order.")


SYSTEM_PROMPT = """You match the way a person said an everyday food unit to a standard unit, \
for a global food-tracking app. Users speak Hindi, English or Hinglish, so a phrase may be in \
any of these, in Latin script ("badi katori", "chammach", "big bowl").

You get the standard units, each with its kind, its amounts and the other ways people already \
say it, and a list of unit phrases as said.

For each phrase
- If it means one of the standard units, return that unit's name exactly. Words for the same \
thing in Hindi and English are the same unit (katori and bowl, chammach and spoon, gilas and \
glass), and so are plurals and spelling variants.
- A size word picks the size: bada, badi, big and large mean the large size; chhota, chhoti \
and small mean the small size. "badi katori" is large katori, never katori. With no size word \
it is the regular size.
- Never define a new unit that means the same as a standard unit or one of its other names: \
"chote chammach" is teaspoon (said as chhota chammach), "bada chamach" is tablespoon (said as \
bada chammach), "bowl bhar" (a bowlful) is katori.
- Only if no standard unit means the same, define a new_unit and return its name as unit_name. \
Name it in lowercase, singular English, size word first ("large mug").
  - utensil: a container or measure that holds about the same amount whatever is in it \
(bowl, spoon, glass, cup, ladle). Give ml_per_unit for a liquid and grams_per_unit for a \
solid. Keep sizes consistent with the standard units: a small one holds less than the regular \
one, and a large one holds more.
  - count: one item or one piece of a food, whose amount depends on the food (piece, slice, \
scoop, packet, handful). No amounts.
  - always_estimate: a serving that varies too much to fix even for one food (plate, thali). \
No amounts."""


class UnitMatchError(Exception):
    """Claude could not match units (misconfiguration, API failure, refusal or gaps)."""


_model: ChatAnthropic | None = None
_matcher: Runnable | None = None


def _get_matcher() -> Runnable:
    global _model, _matcher
    if _matcher is None:
        if not settings.anthropic_api_key:
            raise UnitMatchError("ANTHROPIC_API_KEY is not configured")
        _model = ChatAnthropic(
            model=MODEL,
            api_key=settings.anthropic_api_key,
            effort=EFFORT,
            max_tokens=MAX_TOKENS,
            timeout=TIMEOUT_SECONDS,
            # Retries 429/5xx/connection errors with backoff (Anthropic SDK default is 2).
            max_retries=2,
            # No server-side refusal fallback: Haiku 5.5 doesn't support one. A refusal leaves
            # no parsed output, which match_units raises as UnitMatchError.
        )
        # json_schema = native structured outputs: the reply is validated against the schema.
        _matcher = _model.with_structured_output(
            AliasMatches, method="json_schema", include_raw=True
        )
    return _matcher


async def close_client() -> None:
    global _model, _matcher
    if _model is not None:
        await _model._async_client.close()
    _model = _matcher = None


def _describe(unit: UnitInfo, other_names: Sequence[str]) -> str:
    if unit.kind == "utensil":
        kind = f"utensil: {unit.ml_per_unit:g} ml liquid, {unit.grams_per_unit:g} g solid"
    else:
        kind = unit.kind
    also = f"; also said as: {', '.join(other_names)}" if other_names else ""
    return f"- {unit.name} ({kind}{also})"


def _resolve(match: AliasMatch, catalog: dict[str, UnitInfo]) -> UnitInfo:
    """The standard unit a match names, existing or new. Raises UnitMatchError."""
    name = " ".join(match.unit_name.lower().split())
    if name in catalog:
        return catalog[name]
    new = match.new_unit
    if new is None or " ".join(new.name.lower().split()) != name:
        raise UnitMatchError("Claude named an unknown unit without defining it")
    is_utensil = new.kind == "utensil"
    if is_utensil != (new.ml_per_unit is not None and new.grams_per_unit is not None):
        raise UnitMatchError("Claude defined a unit with amounts that don't fit its kind")
    return UnitInfo(
        name=name,
        kind=new.kind,
        ml_per_unit=new.ml_per_unit if is_utensil else None,
        grams_per_unit=new.grams_per_unit if is_utensil else None,
    )


async def match_units(
    aliases: Collection[str],
    catalog: Sequence[UnitInfo],
    known_aliases: Mapping[str, Sequence[str]],
) -> dict[str, UnitInfo]:
    """Match each alias to a unit in `catalog` or a new one, keyed by alias.

    known_aliases: {unit name: the other ways it is already said}, shown with each unit.

    Raises UnitMatchError, also when Claude leaves out any alias.
    """
    units = "\n".join(_describe(u, known_aliases.get(u.name, [])) for u in catalog)
    phrases = "\n".join(f"- {alias}" for alias in aliases)
    messages = [
        SystemMessage(
            content=[
                {"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}
            ]
        ),
        HumanMessage(
            content=f"<standard_units>\n{units}\n</standard_units>\n\n"
            f"<phrases>\n{phrases}\n</phrases>"
        ),
    ]
    try:
        result = await _get_matcher().ainvoke(messages, config={"run_name": "unit_matcher"})
    except APIError as e:
        raise UnitMatchError(str(e)) from e

    matches: AliasMatches | None = result["parsed"]
    if matches is None:
        stop_reason = result["raw"].response_metadata.get("stop_reason")
        raise UnitMatchError(f"No structured output (stop_reason={stop_reason})") from result[
            "parsing_error"
        ]

    by_name = {u.name: u for u in catalog}
    wanted = set(aliases)
    matched = {m.alias: _resolve(m, by_name) for m in matches.matches if m.alias in wanted}
    if len(matched) < len(wanted):
        # Counts only; the phrases are user content and stay out of logs.
        raise UnitMatchError(f"Claude matched {len(matched)} of {len(wanted)} units")
    logger.debug("Matched %d units", len(matched))
    return matched
