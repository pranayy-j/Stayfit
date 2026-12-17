"""LangGraph pipeline for a voice update.

    START → classify_transcript ─┬─ eating ──────→ extract_food_items → save
                                 └─ not eating ──→ reject_not_eating_update ✗ (raises)

    save (save_voice_update) ─┬─ no food recognized → END
                              └─ accepted → ⏸ pause: the service commits and responds 200
                                            ↓ resumed by a background task
                                 lookup_foods ─┬─ all in calorie_chart ─────────────────────┐
                                               └─ new names → embed_unknown_foods             │
                          embed_unknown_foods → find_candidates ─┬─ candidates → match_foods  │
                                                                 └─ none ───┐                 │
                                  match_foods ─┬─ all matched ──────────────┼─→ embed_food_names
                                               └─ some not → estimate_nutrition ┘   → lookup_units
                                 lookup_units ─┬─ all phrases known ─────────────┐
                                               └─ new phrases → match_units ──────┴→ lookup_portions
                              lookup_portions ─┬─ nothing to estimate ───────────┐
                                               └─ missing → estimate_portions ────┴→ save_food_logs

A transcript JEV doesn't judge to be an eating update is rejected: reject_not_eating_update
raises NotEatingUpdateError, so nothing is stored and the user is told it isn't an eating
update.

An eating update is always accepted; nothing goes back to the user for more detail. Unclear
parts get defaults: an unclear time is taken as the time of recording, an unclear quantity as one
serving. A word Claude doesn't recognize as a food is dropped. If no food is left, the update is
stored with nothing to log.

lookup_foods finds each food in the calorie chart by its exact name. A name that isn't there
may still be a food the chart has under another name (chapati for roti, kela for banana), so
that the same food always logs the same nutrition:
- embed_unknown_foods embeds the name (Voyage) and find_candidates takes the 5 chart foods with
  the closest names (food_names, pgvector).
- match_foods asks Claude Haiku whether one is exactly the same food, differing only in language,
  spelling, singular or plural, or a synonym. If so, save_food_logs adds the name to the chart as
  a copy of that food: same nutrition, and its portions copied once.
- Otherwise Claude Sonnet estimates the food's nutrition, with its other names in English and
  Hindi, singular and plural (estimate_nutrition).
- embed_food_names embeds the names to keep: an estimated food's own names, and a copied name
  under the food it was copied from, so later names find that food more easily.
Either way the name is then in the chart, and the next time it is said lookup_foods finds it with
no Claude or Voyage call.

The amount is kept exactly as said ("2 badi katori", "168 g") and shown back to the user that
way. Said in grams, ml or another weight or volume measure, it is used as is. Said in an
everyday unit, it is turned into grams or ml from tables, so the same words always give the
same amount:
- lookup_units finds the standard unit for the phrase in everyday_unit_aliases ("badi katori"
  and "big bowl" are both large katori). Claude matches a phrase nobody has said before
  (match_units); save_food_logs keeps the match, so the phrase never needs Claude again.
- A utensil (katori, spoon, glass) holds a fixed amount: its ml for a liquid, its g for a solid.
- A count unit (piece, slice, scoop) holds an amount that depends on the food. lookup_portions
  finds it in food_unit_portions; Claude estimates a missing one (estimate_portions) and
  save_food_logs keeps it.
- A plate varies too much to keep: Claude estimates it every time.

The run pauses before lookup_foods so the response doesn't wait on the nutrition lookup and the
Claude estimate. The paused state lives in an in-memory checkpointer, keyed by the voice update
id as thread id, and holds only plain data (no ORM objects), since it outlives the request's DB
session.

Each node does one step and returns only the state keys it owns.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, NotRequired, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CalorieChartItem, EatingTrackerEntry, EverydayUnit, VoiceUpdate
from app.repositories.calorie_chart_repository import CalorieChartRepository
from app.repositories.eating_tracker_repository import EatingTrackerRepository
from app.repositories.everyday_unit_repository import EverydayUnitRepository
from app.repositories.food_name_repository import FoodNameRepository
from app.repositories.food_unit_portion_repository import FoodUnitPortionRepository
from app.repositories.voice_update_repository import VoiceUpdateRepository
from app.services import (
    eating_classifier,
    food_embedder,
    food_extractor,
    food_matcher,
    nutrition_estimator,
    portion_estimator,
    unit_matcher,
)
from app.services.eating_classifier import NotEatingUpdateError
from app.services.food_names import clean_names
from app.services.meal_time import Meal, TimeReference, meal_at, resolve_consumed_at
from app.services.nutrition import consumed_nutrition
from app.services.nutrition_estimator import FoodNutrition
from app.services.portions import (
    ChartUnit,
    UnitInfo,
    metric_amount,
    metric_code,
    normalize_alias,
    utensil_amount,
)

EatingStatus = Literal["accepted"]

# The node the run pauses before; the background task resumes from here.
RESUME_NODE = "lookup_foods"

# How many chart foods with similar names Claude chooses among for a new name.
CANDIDATES_PER_FOOD = 5


@dataclass(frozen=True)
class FoodItem:
    name: str  # as said, e.g. "rotia"
    canonical_name: str  # lowercase and singular, e.g. "roti"; the calorie_chart key
    # The amount exactly as said, shown back to the user: 2 "badi katori", 168 "g".
    quantity: float
    unit: str
    # Set when said in a weight or volume measure; otherwise worked out from the everyday unit.
    metric_quantity: float | None
    metric_unit: ChartUnit | None
    quantity_is_default: bool
    consumed_at: datetime  # in the recording's own UTC offset
    meal: Meal

    @property
    def alias(self) -> str | None:
        """The everyday unit's lookup key; None when said in g, ml or the like."""
        return None if self.metric_quantity is not None else normalize_alias(self.unit)


@dataclass(frozen=True)
class NewFoodName:
    """A name to keep in food_names, under the chart food it names."""

    food: str  # the chart food's name
    name: str
    embedding: list[float]


class VoiceUpdateState(TypedDict):
    # Inputs
    voice_update_id: uuid.UUID
    user_id: uuid.UUID
    timezone: str
    transcript: str
    client_timestamp: datetime
    # Filled in by nodes
    is_eating_update: NotRequired[bool]
    eating_status: NotRequired[EatingStatus | None]
    food_items: NotRequired[list[FoodItem]]
    voice_update_created_at: NotRequired[datetime]
    # g or ml for each food already in calorie_chart
    known_food_units: NotRequired[dict[str, ChartUnit]]
    unknown_foods: NotRequired[list[str]]
    query_embeddings: NotRequired[dict[str, list[float]]]
    # {new name: {chart food with a close name: that food's names}}
    candidates: NotRequired[dict[str, dict[str, list[str]]]]
    # g or ml of each candidate food
    candidate_units: NotRequired[dict[str, ChartUnit]]
    # {new name: the chart food it is}: added to the chart as a copy of that food
    copies: NotRequired[dict[str, str]]
    estimates: NotRequired[dict[str, FoodNutrition]]
    new_food_names: NotRequired[list[NewFoodName]]
    # Unit phrases found in everyday_unit_aliases: {alias: unit}
    known_units: NotRequired[dict[str, UnitInfo]]
    unknown_aliases: NotRequired[list[str]]
    # Every standard unit; read only when there are aliases for Claude to match
    unit_catalog: NotRequired[list[UnitInfo]]
    # {standard unit name: the other ways it is already said}, read with unit_catalog
    unit_aliases: NotRequired[dict[str, list[str]]]
    matched_units: NotRequired[dict[str, UnitInfo]]
    # Amount per count unit found in food_unit_portions: {food: {unit name: amount}}
    known_portions: NotRequired[dict[str, dict[str, float]]]
    # (food, g or ml, unit name) for Claude: missing count portions, and every plate
    portion_questions: NotRequired[list[tuple[str, ChartUnit, str]]]
    estimated_portions: NotRequired[dict[str, dict[str, float]]]


@dataclass(frozen=True)
class VoiceUpdateContext:
    """Per-request dependencies; kept out of state so state stays plain data."""

    db: AsyncSession


def _unit_of(state: VoiceUpdateState, alias: str) -> UnitInfo:
    return state.get("known_units", {}).get(alias) or state["matched_units"][alias]


def _food_unit_of(state: VoiceUpdateState, food: str) -> ChartUnit:
    known = state.get("known_food_units", {})
    if food in known:
        return known[food]
    copies = state.get("copies", {})
    if food in copies:
        return state["candidate_units"][copies[food]]
    return state["estimates"][food].metric_unit


def _unmatched_foods(state: VoiceUpdateState) -> list[str]:
    copies = state.get("copies", {})
    return [food for food in state["unknown_foods"] if food not in copies]


def _everyday_items(state: VoiceUpdateState) -> list[FoodItem]:
    return [item for item in state["food_items"] if item.alias is not None]


async def classify_transcript(state: VoiceUpdateState) -> dict:
    is_eating = await eating_classifier.is_eating_update(state["transcript"])
    return {
        "is_eating_update": is_eating,
        "eating_status": None,
        "food_items": [],
    }


def route_after_classify(state: VoiceUpdateState) -> str:
    return "extract_food_items" if state["is_eating_update"] else "reject_not_eating_update"


async def reject_not_eating_update(state: VoiceUpdateState) -> dict:
    # Raising ends the run before anything is stored; the controller tells the user why.
    raise NotEatingUpdateError


async def extract_food_items(state: VoiceUpdateState) -> dict:
    extracted = await food_extractor.extract_food_items(state["transcript"])
    recorded_at = state["client_timestamp"]
    items = []
    # A word that isn't a food can't be given a default, so it's dropped.
    for item in (i for i in extracted if i.food_recognized):
        time_said = item.time if item.time_understood else TimeReference(kind="now")
        consumed_at = resolve_consumed_at(time_said, recorded_at)
        code = metric_code(item.unit, item.metric_unit)
        metric = metric_amount(item.quantity, code) if code else None
        items.append(
            FoodItem(
                name=item.name,
                canonical_name=" ".join(item.canonical_name.lower().split()),
                quantity=item.quantity,
                unit=" ".join(item.unit.split()),
                metric_quantity=metric[0] if metric else None,
                metric_unit=metric[1] if metric else None,
                # Claude's amount for an unclear quantity is its guess at one serving.
                quantity_is_default=item.quantity_is_default or not item.quantity_understood,
                consumed_at=consumed_at,
                meal=time_said.meal or meal_at(consumed_at.time()),
            )
        )
    # With nothing recognized there is nothing to log; the update is still stored.
    return {"eating_status": "accepted" if items else None, "food_items": items}


async def save_voice_update(state: VoiceUpdateState, runtime: Runtime[VoiceUpdateContext]) -> dict:
    # Stages the row only; the caller owns the transaction and commits.
    accepted = state["eating_status"] == "accepted"
    voice_update = await VoiceUpdateRepository(runtime.context.db).add(
        VoiceUpdate(
            id=state["voice_update_id"],
            user_id=state["user_id"],
            client_timestamp=state["client_timestamp"],
            timezone=state["timezone"],
            transcript=state["transcript"],
            is_eating_update=state["is_eating_update"],
            food_logging_status="pending" if accepted else None,
        )
    )
    return {"voice_update_created_at": voice_update.created_at}


def route_after_save(state: VoiceUpdateState) -> str:
    return RESUME_NODE if state["eating_status"] == "accepted" else END


async def lookup_foods(state: VoiceUpdateState, runtime: Runtime[VoiceUpdateContext]) -> dict:
    db = runtime.context.db
    names = {item.canonical_name for item in state["food_items"]}
    known = await CalorieChartRepository(db).get_by_names(names)
    known_food_units = {name: food.metric_unit_name for name, food in known.items()}
    # End the read-only transaction so no DB connection is held during the AI calls.
    await db.rollback()
    return {
        "known_food_units": known_food_units,
        "unknown_foods": sorted(names - known_food_units.keys()),
    }


def route_after_lookup_foods(state: VoiceUpdateState) -> str:
    return "embed_unknown_foods" if state["unknown_foods"] else "lookup_units"


async def embed_unknown_foods(state: VoiceUpdateState) -> dict:
    names = state["unknown_foods"]
    embeddings = await food_embedder.embed_queries(names)
    return {"query_embeddings": dict(zip(names, embeddings, strict=True))}


async def find_candidates(state: VoiceUpdateState, runtime: Runtime[VoiceUpdateContext]) -> dict:
    db = runtime.context.db
    repo = FoodNameRepository(db)
    nearest = {
        name: await repo.nearest_foods(embedding, CANDIDATES_PER_FOOD)
        for name, embedding in state["query_embeddings"].items()
    }
    foods = {food.id: food for found in nearest.values() for food in found}
    names = await repo.names_of(foods.keys())
    candidates = {
        name: {food.food_item: names.get(food.id, [food.food_item]) for food in found}
        for name, found in nearest.items()
        if found
    }
    units = {food.food_item: food.metric_unit_name for food in foods.values()}
    # End the read-only transaction so no DB connection is held during the AI calls.
    await db.rollback()
    return {"candidates": candidates, "candidate_units": units}


def route_after_find_candidates(state: VoiceUpdateState) -> str:
    return "match_foods" if state["candidates"] else "estimate_nutrition"


async def match_foods(state: VoiceUpdateState) -> dict:
    matches = await food_matcher.match_foods(state["candidates"])
    return {"copies": {name: match for name, match in matches.items() if match is not None}}


def route_after_match_foods(state: VoiceUpdateState) -> str:
    return "estimate_nutrition" if _unmatched_foods(state) else "embed_food_names"


async def estimate_nutrition(state: VoiceUpdateState) -> dict:
    return {"estimates": await nutrition_estimator.estimate_nutrition(_unmatched_foods(state))}


async def embed_food_names(state: VoiceUpdateState) -> dict:
    # An estimated food's own names, and a copied name under the food it was copied from.
    to_keep = [
        (food, name)
        for food, estimate in state.get("estimates", {}).items()
        for name in clean_names(food, estimate.other_names)
    ] + [(original, name) for name, original in state.get("copies", {}).items()]
    embeddings = await food_embedder.embed_names([name for _, name in to_keep])
    return {
        "new_food_names": [
            NewFoodName(food, name, embedding)
            for (food, name), embedding in zip(to_keep, embeddings, strict=True)
        ]
    }


async def lookup_units(state: VoiceUpdateState, runtime: Runtime[VoiceUpdateContext]) -> dict:
    aliases = {item.alias for item in _everyday_items(state)}
    if not aliases:
        return {"known_units": {}, "unknown_aliases": [], "unit_catalog": [], "unit_aliases": {}}
    db = runtime.context.db
    units = EverydayUnitRepository(db)
    known = {
        alias: UnitInfo.of(unit) for alias, unit in (await units.get_by_aliases(aliases)).items()
    }
    unknown = sorted(aliases - known.keys())
    catalog = [UnitInfo.of(unit) for unit in await units.get_all()] if unknown else []
    unit_aliases = await units.get_aliases_by_unit() if unknown else {}
    # End the read-only transaction so no DB connection is held during the AI calls.
    await db.rollback()
    return {
        "known_units": known,
        "unknown_aliases": unknown,
        "unit_catalog": catalog,
        "unit_aliases": unit_aliases,
    }


def route_after_lookup_units(state: VoiceUpdateState) -> str:
    return "match_units" if state["unknown_aliases"] else "lookup_portions"


async def match_units(state: VoiceUpdateState) -> dict:
    matched = await unit_matcher.match_units(
        state["unknown_aliases"], state["unit_catalog"], state["unit_aliases"]
    )
    return {"matched_units": matched}


async def lookup_portions(state: VoiceUpdateState, runtime: Runtime[VoiceUpdateContext]) -> dict:
    # A food being copied has its original's portions: look those up.
    source = state.get("copies", {})
    counted: set[tuple[str, str]] = set()
    plates: set[tuple[str, str]] = set()
    for item in _everyday_items(state):
        unit = _unit_of(state, item.alias)
        if unit.kind == "count":
            counted.add((item.canonical_name, unit.name))
        elif unit.kind == "always_estimate":
            plates.add((item.canonical_name, unit.name))
    known: dict[str, dict[str, float]] = {}
    if counted:
        db = runtime.context.db
        amounts = await FoodUnitPortionRepository(db).get_amounts(
            {(source.get(food, food), unit) for food, unit in counted}
        )
        # End the read-only transaction so no DB connection is held during the AI calls.
        await db.rollback()
        for food, unit in counted:
            amount = amounts.get((source.get(food, food), unit))
            if amount is not None:
                known.setdefault(food, {})[unit] = amount
    missing = {(f, u) for f, u in counted if u not in known.get(f, {})} | plates
    questions = [(food, _food_unit_of(state, food), unit) for food, unit in sorted(missing)]
    return {"known_portions": known, "portion_questions": questions}


def route_after_lookup_portions(state: VoiceUpdateState) -> str:
    return "estimate_portions" if state["portion_questions"] else "save_food_logs"


async def estimate_portions(state: VoiceUpdateState) -> dict:
    amounts = await portion_estimator.estimate_portions(
        [tuple(q) for q in state["portion_questions"]]
    )
    estimated: dict[str, dict[str, float]] = {}
    for (food, unit), amount in amounts.items():
        estimated.setdefault(food, {})[unit] = amount
    return {"estimated_portions": estimated}


async def _save_new_units(db: AsyncSession, state: VoiceUpdateState) -> dict[str, EverydayUnit]:
    """Store the units and aliases Claude matched; return every unit the items use, by name."""
    repo = EverydayUnitRepository(db)
    matched = state.get("matched_units", {})
    await repo.add_missing_units(
        [
            {
                "name": u.name,
                "kind": u.kind,
                "ml_per_unit": u.ml_per_unit,
                "grams_per_unit": u.grams_per_unit,
            }
            for u in {u.name: u for u in matched.values()}.values()
        ]
    )
    names = {_unit_of(state, item.alias).name for item in _everyday_items(state)}
    # Read back: another request may have stored a unit of the same name first.
    units = await repo.get_by_names(names)
    await repo.add_missing_aliases(
        [{"alias": alias, "unit_id": units[u.name].id} for alias, u in matched.items()]
    )
    return units


async def _save_new_portions(
    db: AsyncSession,
    state: VoiceUpdateState,
    foods: dict[str, CalorieChartItem],
    units: dict[str, EverydayUnit],
) -> None:
    """Store estimated count-unit portions. Plate estimates are used once and not kept."""
    await FoodUnitPortionRepository(db).add_missing(
        [
            {
                "food_item_id": foods[food].id,
                "unit_id": units[unit].id,
                "amount_per_unit": amount,
            }
            for food, by_unit in state.get("estimated_portions", {}).items()
            for unit, amount in by_unit.items()
            if units[unit].kind == "count"
        ]
    )


def _metric_amount_of(
    state: VoiceUpdateState,
    item: FoodItem,
    food: CalorieChartItem,
    units: dict[str, EverydayUnit],
) -> tuple[float, ChartUnit]:
    """The item's amount in g or ml."""
    if item.metric_quantity is not None:
        return item.metric_quantity, item.metric_unit
    unit = units[_unit_of(state, item.alias).name]
    if unit.kind == "utensil":
        per_unit = utensil_amount(UnitInfo.of(unit), food.metric_unit_name)
    else:
        known = state.get("known_portions", {}).get(item.canonical_name, {})
        per_unit = (
            known.get(unit.name) or state["estimated_portions"][item.canonical_name][unit.name]
        )
    return round(item.quantity * per_unit, 2), food.metric_unit_name


async def _save_new_foods(db: AsyncSession, state: VoiceUpdateState) -> dict[str, CalorieChartItem]:
    """Store estimated foods, copies and their names; return every food the items name, and
    every food copied from, by name."""
    chart = CalorieChartRepository(db)
    await chart.add_missing([food.chart_values() for food in state.get("estimates", {}).values()])
    copies = state.get("copies", {})
    originals = await chart.get_by_names(set(copies.values()))
    await chart.add_missing(
        [
            {
                "food_item": name,
                "copied_from_id": originals[original].id,
                "metric_unit_name": originals[original].metric_unit_name,
                "calories_per_100": originals[original].calories_per_100,
                "protein_g_per_100": originals[original].protein_g_per_100,
                "carbs_g_per_100": originals[original].carbs_g_per_100,
                "fats_g_per_100": originals[original].fats_g_per_100,
                "fibre_g_per_100": originals[original].fibre_g_per_100,
            }
            for name, original in copies.items()
        ]
    )
    foods = {
        **originals,
        **await chart.get_by_names({i.canonical_name for i in state["food_items"]}),
    }
    portions = FoodUnitPortionRepository(db)
    for name, original in copies.items():
        await portions.copy_all(originals[original].id, foods[name].id)
    await FoodNameRepository(db).add_missing(
        [
            {"food_item_id": foods[n.food].id, "name": n.name, "embedding": n.embedding}
            for n in state.get("new_food_names", [])
        ]
    )
    return foods


async def save_food_logs(state: VoiceUpdateState, runtime: Runtime[VoiceUpdateContext]) -> dict:
    # Stages rows only; the caller owns the transaction and commits.
    db = runtime.context.db
    items = state["food_items"]
    foods = await _save_new_foods(db, state)
    units = await _save_new_units(db, state)
    await _save_new_portions(db, state, foods, units)
    entries = []
    for item in items:
        food = foods[item.canonical_name]
        metric_quantity, metric_unit = _metric_amount_of(state, item, food, units)
        nutrition = consumed_nutrition(food, metric_quantity)
        entries.append(
            EatingTrackerEntry(
                user_id=state["user_id"],
                food_item_id=food.id,
                voice_update_id=state["voice_update_id"],
                food_name_as_said=item.name,
                quantity=item.quantity,
                unit=item.unit,
                unit_id=units[_unit_of(state, item.alias).name].id if item.alias else None,
                metric_quantity=metric_quantity,
                metric_unit=metric_unit,
                quantity_is_default=item.quantity_is_default,
                date_eaten=item.consumed_at.date(),
                time_eaten=item.consumed_at.time(),
                utc_offset_minutes=int(item.consumed_at.utcoffset().total_seconds() // 60),
                meal_type=item.meal.value,
                calories=nutrition.calories,
                protein_g=nutrition.protein_g,
                carbs_g=nutrition.carbs_g,
                fats_g=nutrition.fats_g,
                fibre_g=nutrition.fibre_g,
            )
        )
    await EatingTrackerRepository(db).add_all(entries)
    return {}


def build_voice_update_graph():
    graph = StateGraph(VoiceUpdateState, context_schema=VoiceUpdateContext)
    graph.add_node(classify_transcript)
    graph.add_node(reject_not_eating_update)
    graph.add_node(extract_food_items)
    graph.add_node(save_voice_update)
    graph.add_node(lookup_foods)
    graph.add_node(embed_unknown_foods)
    graph.add_node(find_candidates)
    graph.add_node(match_foods)
    graph.add_node(estimate_nutrition)
    graph.add_node(embed_food_names)
    graph.add_node(lookup_units)
    graph.add_node(match_units)
    graph.add_node(lookup_portions)
    graph.add_node(estimate_portions)
    graph.add_node(save_food_logs)
    # All AI calls run before touching the DB, so no connection is held while waiting on them.
    graph.add_edge(START, "classify_transcript")
    graph.add_conditional_edges(
        "classify_transcript",
        route_after_classify,
        ["extract_food_items", "reject_not_eating_update"],
    )
    graph.add_edge("reject_not_eating_update", END)
    graph.add_edge("extract_food_items", "save_voice_update")
    graph.add_conditional_edges("save_voice_update", route_after_save, [RESUME_NODE, END])
    graph.add_conditional_edges(
        "lookup_foods", route_after_lookup_foods, ["embed_unknown_foods", "lookup_units"]
    )
    graph.add_edge("embed_unknown_foods", "find_candidates")
    graph.add_conditional_edges(
        "find_candidates", route_after_find_candidates, ["match_foods", "estimate_nutrition"]
    )
    graph.add_conditional_edges(
        "match_foods", route_after_match_foods, ["estimate_nutrition", "embed_food_names"]
    )
    graph.add_edge("estimate_nutrition", "embed_food_names")
    graph.add_edge("embed_food_names", "lookup_units")
    graph.add_conditional_edges(
        "lookup_units", route_after_lookup_units, ["match_units", "lookup_portions"]
    )
    graph.add_edge("match_units", "lookup_portions")
    graph.add_conditional_edges(
        "lookup_portions", route_after_lookup_portions, ["estimate_portions", "save_food_logs"]
    )
    graph.add_edge("estimate_portions", "save_food_logs")
    graph.add_edge("save_food_logs", END)
    # Only our own state types may be loaded back from a checkpoint.
    serde = JsonPlusSerializer(
        allowed_msgpack_modules=[
            (t.__module__, t.__name__)
            for t in (FoodItem, Meal, FoodNutrition, UnitInfo, NewFoodName)
        ]
    )
    return graph.compile(checkpointer=InMemorySaver(serde=serde), interrupt_before=[RESUME_NODE])


# Compiled once; safe to share across concurrent requests (each run has its own thread id).
voice_update_graph = build_voice_update_graph()
