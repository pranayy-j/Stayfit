import asyncio
import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db import SessionLocal
from app.main import app
from app.models import (
    CalorieChartItem,
    EatingTrackerEntry,
    EverydayUnit,
    EverydayUnitAlias,
    FoodName,
    FoodUnitPortion,
    User,
    VoiceUpdate,
)
from app.schemas.voice_update import MAX_TRANSCRIPT_CHARS, NOT_EATING_UPDATE_DETAIL
from app.services import (
    eating_classifier,
    food_embedder,
    food_extractor,
    food_matcher,
    nutrition_estimator,
    portion_estimator,
    unit_matcher,
)
from app.services.eating_classifier import ClassificationError
from app.services.food_embedder import EmbeddingError
from app.services.food_extractor import ExtractedFoodItem, ExtractionError
from app.services.meal_time import Meal, TimeReference
from app.services.nutrition_estimator import FoodNutrition, NutritionEstimationError
from app.services.portions import UnitInfo
from app.services.token_service import create_access_token
from app.services.unit_matcher import UnitMatchError
from app.workflows.voice_update_graph import extract_food_items, voice_update_graph

client = TestClient(app)

PAYLOAD = {"voice-transcript": "Ran 5k this morning.", "timestamp": "2026-10-20T07:30:00+05:30"}


@pytest.fixture
def jev_probability(monkeypatch: pytest.MonkeyPatch) -> dict[str, float]:
    """Stub JEV; set holder["p"] to control the returned probability."""
    holder = {"p": 0.9}

    async def fake(_: str) -> float:
        return holder["p"]

    monkeypatch.setattr(eating_classifier, "eating_update_probability", fake)
    return holder


def dal(name: str = "dal", **flags: bool) -> ExtractedFoodItem:
    return ExtractedFoodItem(
        name=name,
        canonical_name=name,
        quantity=1,
        unit="katori",
        metric_unit=None,
        quantity_is_default=True,
        time=TimeReference(kind="meal", meal=Meal.lunch, days_ago=0),
        **{"food_recognized": True, "quantity_understood": True, "time_understood": True, **flags},
    )


def said(
    item: ExtractedFoodItem, quantity: float, unit: str, metric_unit: str | None = None
) -> ExtractedFoodItem:
    """The item with an amount the user said."""
    return item.model_copy(
        update={
            "quantity": quantity,
            "unit": unit,
            "metric_unit": metric_unit,
            "quantity_is_default": False,
        }
    )


@pytest.fixture(autouse=True)
def claude_items(monkeypatch: pytest.MonkeyPatch) -> list[ExtractedFoodItem]:
    """Stub Claude; mutate the returned list to control the extracted items."""
    items = [dal()]

    async def fake(_: str) -> list[ExtractedFoodItem]:
        return items

    monkeypatch.setattr(food_extractor, "extract_food_items", fake)
    return items


# Other names the nutrition stub gives a food.
OTHER_NAMES = {"roti": ["rotis", "chapati", "phulka"], "banana": ["bananas", "kela"]}


def nutrition(name: str, kcal: float = 100.0, metric_unit: str = "g") -> FoodNutrition:
    return FoodNutrition(
        food_item=name,
        other_names=OTHER_NAMES.get(name, []),
        metric_unit=metric_unit,
        calories_per_100=kcal,
        protein_g_per_100=5,
        carbs_g_per_100=10,
        fats_g_per_100=2,
        fibre_g_per_100=1,
        alcohol_g_per_100=0,
    )


# Foods the nutrition stub measures in ml; everything else is in g.
LIQUIDS = {"lassi", "chai", "milk"}


@pytest.fixture(autouse=True)
def estimator_calls(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """Stub the nutrition estimate; returns the food names it was asked for, per call."""
    calls: list[list[str]] = []

    async def fake(foods: list[str]) -> dict[str, FoodNutrition]:
        calls.append(list(foods))
        return {n: nutrition(n, metric_unit="ml" if n in LIQUIDS else "g") for n in foods}

    monkeypatch.setattr(nutrition_estimator, "estimate_nutrition", fake)
    return calls


# Names in one group get the same embedding; any other name gets one of its own.
SAME_MEANING = [{"roti", "rotis", "chapati", "phulka", "fulka"}, {"banana", "bananas", "kela"}]


def fake_embedding(name: str) -> list[float]:
    group = next((i for i, g in enumerate(SAME_MEANING) if name in g), None)
    vector = [0.0] * 1024
    vector[group if group is not None else 10 + sum(map(ord, name)) % 1000] = 1.0
    return vector


@pytest.fixture(autouse=True)
def embed_calls(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, list[str]]]:
    """Stub Voyage; returns ("query" or "names", texts) per call."""
    calls: list[tuple[str, list[str]]] = []

    def fake(kind: str):
        async def embed(names: list[str]) -> list[list[float]]:
            calls.append((kind, list(names)))
            return [fake_embedding(n) for n in names]

        return embed

    monkeypatch.setattr(food_embedder, "embed_queries", fake("query"))
    monkeypatch.setattr(food_embedder, "embed_names", fake("names"))
    return calls


@pytest.fixture(autouse=True)
def food_match(monkeypatch: pytest.MonkeyPatch) -> dict:
    """Stub Haiku: a new name matches the first candidate in its SAME_MEANING group.

    ["calls"] records the candidates it was given; set ["never"] to answer no match.
    """
    holder: dict = {"calls": [], "never": False}

    async def fake(candidates: dict[str, dict[str, list[str]]]) -> dict[str, str | None]:
        holder["calls"].append(candidates)
        same = lambda a, b: any(a in g and b in g for g in SAME_MEANING)  # noqa: E731
        return {
            name: None if holder["never"] else next((c for c in options if same(name, c)), None)
            for name, options in candidates.items()
        }

    monkeypatch.setattr(food_matcher, "match_foods", fake)
    return holder


@pytest.fixture(autouse=True)
def matcher(monkeypatch: pytest.MonkeyPatch) -> dict:
    """Stub the unit matcher. Put {alias: UnitInfo} in ["answers"]; ["calls"] records requests."""
    holder: dict = {"answers": {}, "calls": []}

    async def fake(
        aliases: list[str], catalog: list[UnitInfo], known: dict[str, list[str]]
    ) -> dict[str, UnitInfo]:
        holder["calls"].append(list(aliases))
        if any(a not in holder["answers"] for a in aliases):
            raise UnitMatchError("no stubbed answer")
        return {a: holder["answers"][a] for a in aliases}

    monkeypatch.setattr(unit_matcher, "match_units", fake)
    return holder


@pytest.fixture(autouse=True)
def portion_calls(monkeypatch: pytest.MonkeyPatch) -> list[list[tuple]]:
    """Stub the portion estimate at 30 per unit; returns the questions it was asked, per call."""
    calls: list[list[tuple]] = []

    async def fake(questions: list[tuple]) -> dict[tuple[str, str], float]:
        calls.append(list(questions))
        return {(food, unit): 30.0 for food, _, unit in questions}

    monkeypatch.setattr(portion_estimator, "estimate_portions", fake)
    return calls


def auth_header() -> dict[str, str]:
    with SessionLocal() as db:
        user = User(id=uuid.uuid4(), name="Jane", email="jane@example.com", timezone="Asia/Kolkata")
        db.add(user)
        db.commit()
    return {"Authorization": f"Bearer {create_access_token(user.id)}"}


def test_voice_update_above_threshold_is_eating_update(jev_probability: dict) -> None:
    res = client.post("/v1/voice-update", json=PAYLOAD, headers=auth_header())
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "received"
    assert body["is_eating_update"] is True
    assert body["id"] and body["created_at"]
    assert body["eating_status"] == "accepted"
    assert "food_items" not in body


def stored_count() -> int:
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(VoiceUpdate))


def test_unrecognized_word_is_dropped_and_the_rest_logged(
    jev_probability: dict, claude_items: list
) -> None:
    claude_items[:] = [dal(), dal("hcikuje", food_recognized=False)]
    body = post_eating()

    assert body["eating_status"] == "accepted"
    assert [r.food_name_as_said for r in tracker_rows()] == ["dal"]


@pytest.mark.parametrize(
    "items",
    [[], [dal("hcikuje", food_recognized=False)]],
    ids=["no food named", "only unrecognized words"],
)
def test_eating_update_with_no_recognized_food_logs_nothing(
    jev_probability: dict, claude_items: list, estimator_calls: list, items: list
) -> None:
    claude_items[:] = items
    res = client.post("/v1/voice-update", json=PAYLOAD, headers=auth_header())

    assert res.status_code == 200
    body = res.json()
    assert body["is_eating_update"] is True
    assert body["eating_status"] is None
    assert stored_count() == 1
    assert logging_status(body["id"]) is None
    assert estimator_calls == []
    assert tracker_rows() == []
    assert is_forgotten(body["id"])


def test_unclear_time_is_the_time_of_recording(jev_probability: dict, claude_items: list) -> None:
    # "kabhi lunch me dal khayi" said at 20:00: the time can't be read, so it's taken as now.
    claude_items[:] = [dal(time_understood=False)]
    post_eating()

    [row] = tracker_rows()
    assert row.time_eaten.isoformat() == "20:00:00"
    assert row.meal_type == "dinner"


def test_unclear_quantity_is_one_default_serving(jev_probability: dict, claude_items: list) -> None:
    claude_items[:] = [
        dal(quantity_understood=False).model_copy(update={"quantity_is_default": False})
    ]
    post_eating()

    [row] = tracker_rows()
    assert row.quantity_is_default is True
    assert (row.quantity, row.unit) == (1, "katori")


def test_voice_update_defaults_are_accepted(jev_probability: dict, claude_items: list) -> None:
    # "chawal aur daal lunch me": no quantity said, a default serving is fine.
    claude_items[:] = [dal("rice"), dal()]
    res = client.post("/v1/voice-update", json=PAYLOAD, headers=auth_header())
    assert res.status_code == 200
    assert res.json()["eating_status"] == "accepted"
    assert stored_count() == 1


def test_extract_node_resolves_meal_time(claude_items: list) -> None:
    # "aaj lunch me dal khayi", recorded at 20:00 → today 13:30, lunch. Items stay server-side.
    claude_items[:] = [dal()]
    recorded_at = datetime.fromisoformat("2026-10-20T20:00:00+05:30")
    state = {
        "user_id": uuid.uuid4(),
        "transcript": "aaj lunch me dal khayi",
        "client_timestamp": recorded_at,
    }
    update = asyncio.run(extract_food_items(state))
    assert update["eating_status"] == "accepted"
    [item] = update["food_items"]
    assert item.name == "dal"
    assert item.consumed_at == datetime.fromisoformat("2026-10-20T13:30:00+05:30")
    assert item.meal == Meal.lunch


def test_not_eating_update_is_rejected_and_skips_claude(
    jev_probability: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def must_not_run(_: str) -> list:
        raise AssertionError("Claude called for a non-eating update")

    monkeypatch.setattr(food_extractor, "extract_food_items", must_not_run)
    jev_probability["p"] = 0.1
    res = client.post("/v1/voice-update", json=PAYLOAD, headers=auth_header())
    assert res.status_code == 422
    assert res.json() == {"detail": NOT_EATING_UPDATE_DETAIL}
    assert stored_count() == 0


def test_voice_update_claude_failure_returns_502(
    jev_probability: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fail(_: str) -> list:
        raise ExtractionError("boom")

    monkeypatch.setattr(food_extractor, "extract_food_items", fail)
    res = client.post("/v1/voice-update", json=PAYLOAD, headers=auth_header())
    assert res.status_code == 502
    assert res.json() == {"detail": "Food extraction failed"}
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(VoiceUpdate)) == 0


def test_voice_update_is_stored(jev_probability: dict) -> None:
    before = datetime.now(UTC)
    body = client.post("/v1/voice-update", json=PAYLOAD, headers=auth_header()).json()

    with SessionLocal() as db:
        row = db.get(VoiceUpdate, uuid.UUID(body["id"]))
        user = db.scalar(select(User))
    assert row is not None
    assert row.user_id == user.id
    assert row.transcript == PAYLOAD["voice-transcript"]
    assert row.client_timestamp == datetime.fromisoformat(PAYLOAD["timestamp"])
    assert row.created_at >= before
    assert row.timezone == "Asia/Kolkata"
    assert row.is_eating_update is True


@pytest.mark.parametrize("p", [0.75, 0.2])
def test_voice_update_at_or_below_threshold_is_rejected(jev_probability: dict, p: float) -> None:
    jev_probability["p"] = p
    res = client.post("/v1/voice-update", json=PAYLOAD, headers=auth_header())
    assert res.status_code == 422
    assert res.json() == {"detail": NOT_EATING_UPDATE_DETAIL}


def test_voice_update_jev_failure_returns_502(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fail(_: str) -> float:
        raise ClassificationError("boom")

    monkeypatch.setattr(eating_classifier, "eating_update_probability", fail)
    res = client.post("/v1/voice-update", json=PAYLOAD, headers=auth_header())
    assert res.status_code == 502
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(VoiceUpdate)) == 0


def test_voice_update_requires_auth() -> None:
    assert client.post("/v1/voice-update", json=PAYLOAD).status_code == 401


def test_voice_update_validates_body() -> None:
    headers = auth_header()
    missing_ts = {"voice-transcript": "hi"}
    naive_ts = {**PAYLOAD, "timestamp": "2026-10-20T07:30:00"}
    empty = {**PAYLOAD, "voice-transcript": ""}
    for body in (missing_ts, naive_ts, empty):
        assert client.post("/v1/voice-update", json=body, headers=headers).status_code == 422


def test_voice_update_too_long_transcript(jev_probability: dict) -> None:
    headers = auth_header()
    at_limit = {**PAYLOAD, "voice-transcript": "x" * MAX_TRANSCRIPT_CHARS}
    over = {**PAYLOAD, "voice-transcript": "x" * (MAX_TRANSCRIPT_CHARS + 1)}
    assert client.post("/v1/voice-update", json=at_limit, headers=headers).status_code == 200
    res = client.post("/v1/voice-update", json=over, headers=headers)
    assert res.status_code == 413
    assert res.json() == {"detail": "Transcript too long"}


# --- Background food logging -------------------------------------------------------------

EVENING = {"voice-transcript": "aaj lunch me dal khayi", "timestamp": "2026-10-20T20:00:00+05:30"}


def post_eating(payload: dict = EVENING, headers: dict[str, str] | None = None) -> dict:
    # TestClient runs background tasks before returning, so logging has finished here.
    res = client.post("/v1/voice-update", json=payload, headers=headers or auth_header())
    assert res.status_code == 200
    return res.json()


def tracker_rows() -> list[EatingTrackerEntry]:
    with SessionLocal() as db:
        return list(db.scalars(select(EatingTrackerEntry).order_by(EatingTrackerEntry.created_at)))


def chart_rows() -> dict[str, CalorieChartItem]:
    with SessionLocal() as db:
        return {f.food_item: f for f in db.scalars(select(CalorieChartItem))}


def logging_status(voice_update_id: str) -> str | None:
    with SessionLocal() as db:
        return db.get(VoiceUpdate, uuid.UUID(voice_update_id)).food_logging_status


def unit_id(name: str) -> uuid.UUID:
    with SessionLocal() as db:
        return db.scalar(select(EverydayUnit.id).where(EverydayUnit.name == name))


def alias_unit(alias: str) -> str | None:
    with SessionLocal() as db:
        return db.scalar(
            select(EverydayUnit.name)
            .join(EverydayUnitAlias, EverydayUnitAlias.unit_id == EverydayUnit.id)
            .where(EverydayUnitAlias.alias == alias)
        )


def portion_rows() -> dict[tuple[str, str], float]:
    with SessionLocal() as db:
        rows = db.execute(
            select(CalorieChartItem.food_item, EverydayUnit.name, FoodUnitPortion.amount_per_unit)
            .join(CalorieChartItem, CalorieChartItem.id == FoodUnitPortion.food_item_id)
            .join(EverydayUnit, EverydayUnit.id == FoodUnitPortion.unit_id)
        )
        return {(food, unit): amount for food, unit, amount in rows}


def is_forgotten(voice_update_id: str) -> bool:
    config = {"configurable": {"thread_id": voice_update_id}}
    return asyncio.run(voice_update_graph.aget_state(config)).values == {}


def test_new_food_is_estimated_and_logged(jev_probability: dict, estimator_calls: list) -> None:
    body = post_eating()

    assert estimator_calls == [["dal"]]
    dal_chart = chart_rows()["dal"]
    assert dal_chart.metric_unit_name == "g"
    [row] = tracker_rows()
    with SessionLocal() as db:
        user = db.scalar(select(User))
    assert row.user_id == user.id
    assert row.voice_update_id == uuid.UUID(body["id"])
    assert row.food_item_id == dal_chart.id
    assert row.food_name_as_said == "dal"
    assert (row.quantity, row.unit) == (1, "katori")
    # A katori holds 120 g of a solid.
    assert row.unit_id == unit_id("katori")
    assert (row.metric_quantity, row.metric_unit) == (120, "g")
    assert row.quantity_is_default is True
    # "aaj lunch" said at 20:00 IST → 13:30 local, stored as is, with the +05:30 offset.
    assert row.date_eaten.isoformat() == "2026-10-20"
    assert row.time_eaten.isoformat() == "13:30:00"
    assert row.utc_offset_minutes == 330
    assert row.meal_type == "lunch"
    # 120 g at 100 kcal / 5 g protein / 10 g carbs / 2 g fat / 1 g fibre per 100 g.
    assert (row.calories, row.protein_g, row.carbs_g, row.fats_g, row.fibre_g) == (
        120,
        6,
        12,
        2.4,
        1.2,
    )
    assert logging_status(body["id"]) == "done"
    assert is_forgotten(body["id"])


def test_known_food_skips_the_estimate(jev_probability: dict, estimator_calls: list) -> None:
    with SessionLocal() as db:
        db.add(
            CalorieChartItem(
                **nutrition("dal", kcal=120).chart_values(),
            )
        )
        db.commit()
    body = post_eating()

    assert estimator_calls == []
    [row] = tracker_rows()
    assert row.calories == 144
    assert logging_status(body["id"]) == "done"


def test_only_unknown_foods_are_estimated(
    jev_probability: dict, claude_items: list, estimator_calls: list
) -> None:
    with SessionLocal() as db:
        db.add(
            CalorieChartItem(
                **nutrition("dal").chart_values(),
            )
        )
        db.commit()
    claude_items[:] = [dal(), dal("roti")]
    post_eating()

    assert estimator_calls == [["roti"]]
    assert {r.food_name_as_said for r in tracker_rows()} == {"dal", "roti"}


def test_canonical_name_is_the_chart_key(
    jev_probability: dict, claude_items: list, estimator_calls: list
) -> None:
    # "do rotia, phir ek aur roti": two items, one food.
    claude_items[:] = [
        dal("rotia").model_copy(update={"canonical_name": " Roti "}),
        dal("roti"),
    ]
    post_eating()

    assert estimator_calls == [["roti"]]
    assert list(chart_rows()) == ["roti"]
    assert [r.food_name_as_said for r in tracker_rows()] == ["rotia", "roti"]


def test_litres_are_stored_as_ml(jev_probability: dict, claude_items: list) -> None:
    claude_items[:] = [said(dal("lassi"), 0.25, "l", metric_unit="l")]
    post_eating()

    [row] = tracker_rows()
    assert (row.quantity, row.unit, row.unit_id) == (0.25, "l", None)
    assert (row.metric_quantity, row.metric_unit) == (250, "ml")


def test_meal_comes_from_the_time_when_none_is_said(
    jev_probability: dict, claude_items: list
) -> None:
    # "abhi chai pi" at 06:15 → early morning snack.
    claude_items[:] = [dal("chai").model_copy(update={"time": TimeReference(kind="now")})]
    post_eating({**EVENING, "timestamp": "2026-10-20T06:15:00+05:30"})

    [row] = tracker_rows()
    assert row.meal_type == "early_morning_snack"
    assert row.time_eaten.isoformat() == "06:15:00"


def test_estimate_failure_marks_failed_and_stores_no_food(
    jev_probability: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fail(_: dict) -> dict:
        raise NutritionEstimationError("boom")

    monkeypatch.setattr(nutrition_estimator, "estimate_nutrition", fail)
    body = post_eating()

    # The user already got their 200; the voice update stays, marked failed.
    assert body["eating_status"] == "accepted"
    assert logging_status(body["id"]) == "failed"
    assert tracker_rows() == []
    assert chart_rows() == {}
    assert is_forgotten(body["id"])


def test_not_eating_has_no_food_logging(jev_probability: dict, estimator_calls: list) -> None:
    jev_probability["p"] = 0.1
    res = client.post("/v1/voice-update", json=PAYLOAD, headers=auth_header())

    assert res.status_code == 422
    assert estimator_calls == []
    assert tracker_rows() == []
    # The rejected run's checkpoints are dropped (threads read since may be left empty).
    storage = voice_update_graph.checkpointer.storage
    assert not any(checkpoints for thread in storage.values() for checkpoints in thread.values())


# --- Foods found by meaning: embeddings, then Haiku ------------------------------------


def food_names() -> dict[str, set[str]]:
    with SessionLocal() as db:
        rows = db.execute(
            select(CalorieChartItem.food_item, FoodName.name).join(
                CalorieChartItem, CalorieChartItem.id == FoodName.food_item_id
            )
        )
        names: dict[str, set[str]] = {}
        for food, name in rows:
            names.setdefault(food, set()).add(name)
        return names


def second_user_headers() -> dict[str, str]:
    """Another post from the user of the first logged entry."""
    return {"Authorization": f"Bearer {create_access_token(tracker_rows()[0].user_id)}"}


def test_new_food_keeps_its_names_with_embeddings(
    jev_probability: dict, claude_items: list, embed_calls: list, food_match: dict
) -> None:
    claude_items[:] = [dal("roti")]
    post_eating()

    # Chart empty: no candidates, so Haiku isn't asked.
    assert food_match["calls"] == []
    assert embed_calls == [("query", ["roti"]), ("names", ["roti", "rotis", "chapati", "phulka"])]
    assert food_names() == {"roti": {"roti", "rotis", "chapati", "phulka"}}
    with SessionLocal() as db:
        stored = db.scalar(select(FoodName).where(FoodName.name == "phulka"))
    assert list(stored.embedding) == fake_embedding("phulka")


def test_another_name_for_a_chart_food_copies_its_nutrition(
    jev_probability: dict,
    claude_items: list,
    estimator_calls: list,
    embed_calls: list,
    food_match: dict,
) -> None:
    claude_items[:] = [dal("roti")]
    post_eating()
    embed_calls.clear()

    # "fulka" isn't among roti's names, but its embedding is closest to them.
    claude_items[:] = [dal("fulka")]
    body = post_eating(headers=second_user_headers())

    assert estimator_calls == [["roti"]]
    [candidates] = food_match["calls"]
    assert list(candidates) == ["fulka"]
    assert list(candidates["fulka"])[0] == "roti"
    assert set(candidates["fulka"]["roti"]) == {"roti", "rotis", "chapati", "phulka"}
    chart = chart_rows()
    roti, fulka = chart["roti"], chart["fulka"]
    assert fulka.copied_from_id == roti.id
    assert (fulka.calories_per_100, fulka.protein_g_per_100, fulka.metric_unit_name) == (
        roti.calories_per_100,
        roti.protein_g_per_100,
        roti.metric_unit_name,
    )
    # The new name is kept under roti, to help later names find it.
    assert embed_calls == [("query", ["fulka"]), ("names", ["fulka"])]
    assert food_names() == {"roti": {"roti", "rotis", "chapati", "phulka", "fulka"}}
    [_, row] = tracker_rows()
    assert row.food_item_id == fulka.id
    assert row.calories == 120
    assert logging_status(body["id"]) == "done"


def test_copied_food_found_by_exact_name_next_time(
    jev_probability: dict, claude_items: list, embed_calls: list, food_match: dict
) -> None:
    claude_items[:] = [dal("roti")]
    post_eating()
    claude_items[:] = [dal("kela"), dal("fulka")]
    post_eating(headers=second_user_headers())
    embed_calls.clear()
    food_match["calls"].clear()

    post_eating(headers=second_user_headers())

    assert embed_calls == [] and food_match["calls"] == []


def test_copy_takes_the_original_portions(
    jev_probability: dict, claude_items: list, portion_calls: list
) -> None:
    claude_items[:] = [said(dal("roti"), 2, "piece")]
    post_eating()
    claude_items[:] = [said(dal("chapati"), 3, "piece")]
    post_eating(headers=second_user_headers())

    # roti's 30 g a piece was estimated once; chapati got it copied.
    assert portion_calls == [[("roti", "g", "piece")]]
    assert portion_rows() == {("roti", "piece"): 30, ("chapati", "piece"): 30}
    assert [r.metric_quantity for r in tracker_rows()] == [60, 90]


def test_no_match_is_estimated_as_a_new_food(
    jev_probability: dict, claude_items: list, estimator_calls: list, food_match: dict
) -> None:
    claude_items[:] = [dal("roti")]
    post_eating()
    food_match["never"] = True
    claude_items[:] = [dal("chapati")]
    post_eating(headers=second_user_headers())

    assert len(food_match["calls"]) == 1
    assert estimator_calls == [["roti"], ["chapati"]]
    assert chart_rows()["chapati"].copied_from_id is None


def test_known_matched_and_new_foods_in_one_update(
    jev_probability: dict, claude_items: list, estimator_calls: list
) -> None:
    claude_items[:] = [dal("roti")]
    post_eating()
    claude_items[:] = [dal("roti"), dal("phulka"), dal("poha")]
    post_eating(headers=second_user_headers())

    assert estimator_calls == [["roti"], ["poha"]]
    assert chart_rows()["phulka"].copied_from_id == chart_rows()["roti"].id
    assert {r.food_name_as_said for r in tracker_rows()} == {"roti", "phulka", "poha"}


def test_embedding_failure_marks_failed(
    jev_probability: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fail(_: list[str]) -> list:
        raise EmbeddingError("boom")

    monkeypatch.setattr(food_embedder, "embed_queries", fail)
    body = post_eating()

    assert logging_status(body["id"]) == "failed"
    assert tracker_rows() == [] and chart_rows() == {}


# --- Amounts: as said, from the unit tables ----------------------------------------------


def test_grams_said_are_used_as_said(
    jev_probability: dict, claude_items: list, matcher: dict, portion_calls: list
) -> None:
    # "168 gram dal": no conversion, shown back as 168 g.
    claude_items[:] = [said(dal(), 168, "g", metric_unit="g")]
    post_eating()

    [row] = tracker_rows()
    assert (row.quantity, row.unit, row.unit_id) == (168, "g", None)
    assert (row.metric_quantity, row.metric_unit) == (168, "g")
    assert row.quantity_is_default is False
    assert row.calories == 168
    assert matcher["calls"] == [] and portion_calls == []


def test_kilos_and_pounds_become_grams(jev_probability: dict, claude_items: list) -> None:
    claude_items[:] = [
        said(dal(), 0.5, "kilo", metric_unit="kg"),
        said(dal("rice"), 1, "pound", metric_unit="lb"),
    ]
    post_eating()

    assert [(r.quantity, r.unit, r.metric_quantity) for r in tracker_rows()] == [
        (0.5, "kilo", 500),
        (1, "pound", 453.59),
    ]


def test_grams_said_without_a_metric_code_are_still_grams(
    jev_probability: dict, claude_items: list, matcher: dict
) -> None:
    claude_items[:] = [said(dal(), 200, "Grams")]
    post_eating()

    [row] = tracker_rows()
    assert (row.quantity, row.unit, row.unit_id, row.metric_quantity) == (200, "Grams", None, 200)
    assert matcher["calls"] == []


def test_size_words_pick_the_utensil_size_from_aliases(
    jev_probability: dict, claude_items: list, matcher: dict
) -> None:
    # badi katori, big bowl and bada bowl are all large katori: 200 g of a solid each.
    claude_items[:] = [
        said(dal(), 1, "badi katori"),
        said(dal(), 1, "Big  Bowl"),
        said(dal(), 2, "bada bowl"),
        said(dal(), 1, "chhoti katori"),
    ]
    post_eating()

    rows = tracker_rows()
    assert [(r.quantity, r.unit) for r in rows] == [
        (1, "badi katori"),
        (1, "Big Bowl"),
        (2, "bada bowl"),
        (1, "chhoti katori"),
    ]
    assert [r.metric_quantity for r in rows] == [200, 200, 400, 80]
    assert [r.unit_id for r in rows] == [unit_id("large katori")] * 3 + [unit_id("small katori")]
    assert matcher["calls"] == []


def test_a_utensil_holds_ml_of_a_liquid_and_grams_of_a_solid(
    jev_probability: dict, claude_items: list
) -> None:
    # A small katori holds 100 ml of a liquid but 80 g of a solid.
    claude_items[:] = [said(dal("milk"), 1, "small katori"), said(dal(), 1, "small katori")]
    post_eating()

    assert [(r.metric_quantity, r.metric_unit) for r in tracker_rows()] == [(100, "ml"), (80, "g")]


def test_count_portion_is_estimated_once_then_kept(
    jev_probability: dict, claude_items: list, portion_calls: list
) -> None:
    # "do roti": 30 g a piece, estimated the first time only.
    claude_items[:] = [said(dal("roti"), 2, "piece")]
    post_eating()
    headers = {"Authorization": f"Bearer {create_access_token(tracker_rows()[0].user_id)}"}
    post_eating(headers=headers)

    assert portion_calls == [[("roti", "g", "piece")]]
    assert portion_rows() == {("roti", "piece"): 30}
    assert [(r.quantity, r.unit, r.metric_quantity) for r in tracker_rows()] == [
        (2, "piece", 60),
        (2, "piece", 60),
    ]


def test_plate_is_estimated_every_time_and_not_kept(
    jev_probability: dict, claude_items: list, portion_calls: list
) -> None:
    claude_items[:] = [said(dal("poha"), 1, "plate")]
    post_eating()
    headers = {"Authorization": f"Bearer {create_access_token(tracker_rows()[0].user_id)}"}
    post_eating(headers=headers)

    assert portion_calls == [[("poha", "g", "plate")], [("poha", "g", "plate")]]
    assert portion_rows() == {}
    assert [r.unit_id for r in tracker_rows()] == [unit_id("plate")] * 2


def test_new_phrase_is_matched_once_then_found(
    jev_probability: dict, claude_items: list, matcher: dict
) -> None:
    large = UnitInfo("large katori", "utensil", 250, 200)
    matcher["answers"] = {"bada katora": large}
    claude_items[:] = [said(dal(), 1, "bada katora")]
    post_eating()
    headers = {"Authorization": f"Bearer {create_access_token(tracker_rows()[0].user_id)}"}
    post_eating(headers=headers)

    assert matcher["calls"] == [["bada katora"]]
    assert alias_unit("bada katora") == "large katori"
    assert [r.metric_quantity for r in tracker_rows()] == [200, 200]


def test_new_unit_from_claude_is_stored_with_its_alias(
    jev_probability: dict, claude_items: list, matcher: dict
) -> None:
    matcher["answers"] = {"karchi": UnitInfo("ladle", "utensil", 60, 50)}
    claude_items[:] = [said(dal(), 2, "karchi")]
    post_eating()

    with SessionLocal() as db:
        ladle = db.scalar(select(EverydayUnit).where(EverydayUnit.name == "ladle"))
    assert (ladle.kind, ladle.ml_per_unit, ladle.grams_per_unit) == ("utensil", 60, 50)
    assert alias_unit("karchi") == "ladle"
    [row] = tracker_rows()
    assert (row.unit, row.unit_id, row.metric_quantity) == ("karchi", ladle.id, 100)


def test_new_count_unit_from_claude_gets_a_portion(
    jev_probability: dict, claude_items: list, matcher: dict, portion_calls: list
) -> None:
    matcher["answers"] = {"mutthi": UnitInfo("handful", "count")}
    claude_items[:] = [said(dal("peanut"), 1, "mutthi")]
    post_eating()

    assert portion_calls == [[("peanut", "g", "handful")]]
    assert portion_rows() == {("peanut", "handful"): 30}
    [row] = tracker_rows()
    assert (row.unit, row.metric_quantity) == ("mutthi", 30)


def test_unit_match_failure_marks_failed_and_stores_nothing(
    jev_probability: dict, claude_items: list
) -> None:
    claude_items[:] = [said(dal(), 1, "dona")]  # no stubbed answer: the matcher fails
    body = post_eating()

    assert logging_status(body["id"]) == "failed"
    assert tracker_rows() == []
    assert alias_unit("dona") is None
