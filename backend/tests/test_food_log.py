import uuid
from datetime import date, time

from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import CalorieChartItem, EatingTrackerEntry, User, VoiceUpdate
from app.services.token_service import create_access_token

client = TestClient(app)


def make_user(email: str = "jane@example.com") -> tuple[uuid.UUID, dict[str, str]]:
    with SessionLocal() as db:
        user = User(id=uuid.uuid4(), name="Jane", email=email, timezone="Asia/Kolkata")
        db.add(user)
        db.commit()
    return user.id, {"Authorization": f"Bearer {create_access_token(user.id)}"}


def log_food(
    user_id: uuid.UUID, name: str, day: date, at: time, kcal: float = 100, offset: int = 330
) -> None:
    with SessionLocal() as db:
        food = db.query(CalorieChartItem).filter_by(food_item="dal").one_or_none()
        if food is None:
            food = CalorieChartItem(
                food_item="dal",
                everyday_unit_name="katori",
                grams_per_everyday_unit=150,
                metric_unit_name="g",
                calories_per_100=100,
                protein_g_per_100=5,
                carbs_g_per_100=10,
                fats_g_per_100=2,
                fibre_g_per_100=1,
            )
            db.add(food)
        update = VoiceUpdate(
            id=uuid.uuid4(),
            user_id=user_id,
            client_timestamp="2026-12-03T20:00:00+05:30",
            timezone="Asia/Kolkata",
            transcript="x",
            is_eating_update=True,
            food_logging_status="done",
        )
        db.add(update)
        db.flush()
        db.add(
            EatingTrackerEntry(
                user_id=user_id,
                food_item_id=food.id,
                voice_update_id=update.id,
                food_name_as_said=name,
                everyday_quantity=2,
                everyday_unit="piece",
                metric_quantity=60,
                metric_unit="g",
                quantity_is_default=False,
                date_eaten=day,
                time_eaten=at,
                utc_offset_minutes=offset,
                meal_type="lunch",
                calories=kcal,
                protein_g=5,
                carbs_g=10,
                fats_g=2,
                fibre_g=1,
            )
        )
        db.commit()


def test_day_lists_one_entry_per_food_earliest_first() -> None:
    user_id, headers = make_user()
    log_food(user_id, "roti", date(2026, 12, 3), time(13, 30), kcal=180)
    log_food(user_id, "poha", date(2026, 12, 3), time(8, 15))
    log_food(user_id, "dal", date(2026, 12, 2), time(13, 0))

    res = client.get("/v1/days/2026-12-03", headers=headers)

    assert res.status_code == 200
    body = res.json()
    assert body["date"] == "2026-12-03"
    assert [f["food"] for f in body["foods"]] == ["poha", "roti"]
    roti = body["foods"][1]
    assert roti["eaten_at"] == "2026-12-03T13:30:00+05:30"
    assert (roti["everyday_quantity"], roti["everyday_unit"]) == (2, "piece")
    assert roti["meal_type"] == "lunch"
    assert (roti["calories"], roti["protein_g"], roti["carbs_g"], roti["fats_g"]) == (
        180,
        5,
        10,
        2,
    )
    assert roti["fibre_g"] == 1


def test_day_keeps_the_offset_where_it_was_eaten() -> None:
    user_id, headers = make_user()
    log_food(user_id, "bagel", date(2026, 12, 3), time(9, 0), offset=-300)

    [food] = client.get("/v1/days/2026-12-03", headers=headers).json()["foods"]
    assert food["eaten_at"] == "2026-12-03T09:00:00-05:00"


def test_day_with_nothing_logged_is_empty() -> None:
    _, headers = make_user()
    res = client.get("/v1/days/2026-11-28", headers=headers)
    assert res.json() == {"date": "2026-11-28", "foods": []}


def test_day_shows_only_the_users_own_foods() -> None:
    other_id, _ = make_user("other@example.com")
    log_food(other_id, "poha", date(2026, 12, 3), time(8, 15))
    _, headers = make_user()
    assert client.get("/v1/days/2026-12-03", headers=headers).json()["foods"] == []


def test_logged_dates_for_a_month() -> None:
    user_id, headers = make_user()
    log_food(user_id, "poha", date(2026, 12, 1), time(8, 0))
    log_food(user_id, "roti", date(2026, 12, 3), time(13, 0))
    log_food(user_id, "dal", date(2026, 12, 3), time(20, 0))
    log_food(user_id, "chai", date(2026, 11, 30), time(7, 0))
    log_food(user_id, "chai", date(2027, 1, 1), time(7, 0))

    res = client.get("/v1/days", params={"month": "2026-12"}, headers=headers)

    assert res.status_code == 200
    assert res.json() == {"month": "2026-12", "logged_dates": ["2026-12-01", "2026-12-03"]}


def test_logged_dates_needs_a_valid_month() -> None:
    _, headers = make_user()
    for month in ("2026-13", "2026-1", "december"):
        res = client.get("/v1/days", params={"month": month}, headers=headers)
        assert res.status_code == 422


def test_food_log_requires_auth() -> None:
    assert client.get("/v1/days/2026-12-03").status_code == 401
    assert client.get("/v1/days", params={"month": "2026-12"}).status_code == 401
