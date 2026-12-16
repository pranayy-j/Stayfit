import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import settings
from app.db import SessionLocal
from app.main import app
from app.models import User, VoiceUpdate
from app.schemas.voice_update import DAILY_LIMIT_DETAIL
from app.services import eating_classifier, food_extractor
from app.services.daily_limit_service import (
    DAILY_UPDATE_LIMIT,
    DailyLimitReachedError,
    DailyLimitService,
)
from app.services.local_day import local_day
from app.services.token_service import create_access_token

client = TestClient(app)

TIMEZONE = "Asia/Kolkata"
PAYLOAD = {"voice-transcript": "had 2 eggs", "timestamp": "2026-12-16T09:00:00+05:30"}


@pytest.fixture(autouse=True)
def stub_ai(monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    """JEV says eating; Claude finds no food, so each update is stored with nothing to log."""
    stub: dict[str, object] = {"p": 0.9, "extract_calls": 0}

    async def probability(_: str) -> float:
        return stub["p"]

    async def extract(_: str) -> list:
        stub["extract_calls"] += 1
        return []

    monkeypatch.setattr(eating_classifier, "eating_update_probability", probability)
    monkeypatch.setattr(food_extractor, "extract_food_items", extract)
    return stub


def make_user(*, is_premium: bool = False, timezone: str = TIMEZONE) -> uuid.UUID:
    with SessionLocal() as db:
        user = User(
            name="Jane",
            email=f"{uuid.uuid4().hex}@example.com",
            timezone=timezone,
            is_premium=is_premium,
        )
        db.add(user)
        db.commit()
        return user.id


def headers(user_id: uuid.UUID) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}


def seed_updates(user_id: uuid.UUID, count: int, at: datetime | None = None) -> None:
    with SessionLocal() as db:
        for _ in range(count):
            db.add(
                VoiceUpdate(
                    user_id=user_id,
                    client_timestamp=datetime.now(UTC),
                    created_at=at or datetime.now(UTC),
                    timezone=TIMEZONE,
                    transcript="egg",
                    is_eating_update=True,
                )
            )
        db.commit()


def stored(user_id: uuid.UUID) -> int:
    with SessionLocal() as db:
        return db.scalar(
            select(func.count()).select_from(VoiceUpdate).where(VoiceUpdate.user_id == user_id)
        )


def usage(user_id: uuid.UUID) -> dict:
    res = client.get("/v1/usage", headers=headers(user_id))
    assert res.status_code == 200
    return res.json()


def test_new_user_is_not_premium() -> None:
    user_id = make_user()
    assert client.get("/auth/me", headers=headers(user_id)).json()["is_premium"] is False


def test_usage_starts_at_zero_of_eight() -> None:
    body = usage(make_user())
    assert body["is_premium"] is False
    assert body["used"] == 0
    assert body["limit"] == DAILY_UPDATE_LIMIT == 8
    today = local_day(TIMEZONE, datetime.now(UTC))
    assert datetime.fromisoformat(body["resets_at"]) == today.end


def test_usage_counts_only_today_in_the_users_timezone() -> None:
    user_id = make_user()
    today = local_day(TIMEZONE, datetime.now(UTC))
    seed_updates(user_id, 2)
    seed_updates(user_id, 1, at=today.start)  # local midnight: today
    seed_updates(user_id, 3, at=today.start - timedelta(seconds=1))  # yesterday
    seed_updates(make_user(), 4)  # someone else
    assert usage(user_id)["used"] == 3


def test_requires_auth() -> None:
    assert client.get("/v1/usage").status_code == 401


def test_voice_update_counts_toward_the_limit() -> None:
    user_id = make_user()
    seed_updates(user_id, DAILY_UPDATE_LIMIT - 1)
    res = client.post("/v1/voice-update", json=PAYLOAD, headers=headers(user_id))
    assert res.status_code == 200
    assert usage(user_id)["used"] == DAILY_UPDATE_LIMIT


def test_ninth_update_is_refused_before_any_ai_call(stub_ai: dict) -> None:
    user_id = make_user()
    seed_updates(user_id, DAILY_UPDATE_LIMIT)
    res = client.post("/v1/voice-update", json=PAYLOAD, headers=headers(user_id))

    assert res.status_code == 429
    assert res.json() == {"detail": DAILY_LIMIT_DETAIL}
    retry_after = int(res.headers["Retry-After"])
    assert 0 < retry_after <= 25 * 3600
    assert stub_ai["extract_calls"] == 0
    assert stored(user_id) == DAILY_UPDATE_LIMIT


def test_staged_update_over_the_limit_is_rolled_back(monkeypatch: pytest.MonkeyPatch) -> None:
    """A request that passed the early check while another took the last slot is refused."""

    async def no_early_check(*_: object) -> None:
        return None

    monkeypatch.setattr(DailyLimitService, "ensure_room", no_early_check)
    user_id = make_user()
    seed_updates(user_id, DAILY_UPDATE_LIMIT)
    res = client.post("/v1/voice-update", json=PAYLOAD, headers=headers(user_id))
    assert res.status_code == 429
    assert stored(user_id) == DAILY_UPDATE_LIMIT


def test_yesterdays_updates_dont_count() -> None:
    user_id = make_user()
    yesterday = local_day(TIMEZONE, datetime.now(UTC)).start - timedelta(minutes=1)
    seed_updates(user_id, DAILY_UPDATE_LIMIT, at=yesterday)
    res = client.post("/v1/voice-update", json=PAYLOAD, headers=headers(user_id))
    assert res.status_code == 200


def test_rejected_non_eating_update_doesnt_count(stub_ai: dict) -> None:
    user_id = make_user()
    stub_ai["p"] = 0.1
    res = client.post("/v1/voice-update", json=PAYLOAD, headers=headers(user_id))
    assert res.status_code == 422
    assert usage(user_id)["used"] == 0


def test_premium_user_has_no_limit() -> None:
    user_id = make_user(is_premium=True)
    seed_updates(user_id, DAILY_UPDATE_LIMIT + 2)
    res = client.post("/v1/voice-update", json=PAYLOAD, headers=headers(user_id))
    assert res.status_code == 200
    body = usage(user_id)
    assert body["is_premium"] is True
    assert body["limit"] is None


# --- Admin: make a user premium ----------------------------------------------------------


@pytest.fixture
def admin_id(monkeypatch: pytest.MonkeyPatch) -> uuid.UUID:
    """A signed-up user configured as the admin."""
    user_id = make_user()
    monkeypatch.setattr(settings, "admin_user_id", user_id)
    return user_id


def make_premium(user_id: object, as_user: uuid.UUID | None) -> object:
    extra = headers(as_user) if as_user else {}
    return client.post("/v1/admin/premium", json={"user_id": str(user_id)}, headers=extra)


def is_premium(user_id: uuid.UUID) -> bool:
    with SessionLocal() as db:
        return db.get(User, user_id).is_premium


def test_admin_makes_user_premium(admin_id: uuid.UUID) -> None:
    user_id = make_user()
    res = make_premium(user_id, admin_id)
    assert res.status_code == 200
    assert res.json()["id"] == str(user_id)
    assert res.json()["is_premium"] is True
    assert is_premium(user_id)
    # Repeating it is harmless.
    assert make_premium(user_id, admin_id).status_code == 200


def test_make_premium_lifts_the_limit(admin_id: uuid.UUID) -> None:
    user_id = make_user()
    seed_updates(user_id, DAILY_UPDATE_LIMIT)
    make_premium(user_id, admin_id)
    res = client.post("/v1/voice-update", json=PAYLOAD, headers=headers(user_id))
    assert res.status_code == 200


def test_make_premium_unknown_user_is_404(admin_id: uuid.UUID) -> None:
    assert make_premium(uuid.uuid4(), admin_id).status_code == 404


def test_make_premium_needs_sign_in(admin_id: uuid.UUID) -> None:
    user_id = make_user()
    assert make_premium(user_id, None).status_code == 401
    assert not is_premium(user_id)


def test_other_users_cant_make_anyone_premium(admin_id: uuid.UUID) -> None:
    user_id = make_user()
    assert make_premium(user_id, user_id).status_code == 403
    assert not is_premium(user_id)


def test_make_premium_is_refused_when_no_admin_is_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "admin_user_id", None)
    user_id = make_user()
    assert make_premium(user_id, user_id).status_code == 403


def test_admin_is_the_owner_by_default() -> None:
    assert str(settings.admin_user_id) == "b21bc818-4f6c-4819-aa93-43b66b707db1"


def test_concurrent_requests_cant_both_take_the_last_update() -> None:
    """Two transactions each stage an update with 7 already used: only one may commit."""
    user_id = make_user()
    seed_updates(user_id, DAILY_UPDATE_LIMIT - 1)

    async def race() -> list[str]:
        engine = create_async_engine(settings.database_url)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        both_staged = asyncio.Barrier(2)

        async def attempt() -> str:
            async with sessions() as db:
                row = VoiceUpdate(
                    user_id=user_id,
                    client_timestamp=datetime.now(UTC),
                    timezone=TIMEZONE,
                    transcript="egg",
                    is_eating_update=True,
                )
                db.add(row)
                await db.flush()
                await both_staged.wait()  # both rows staged before either checks
                try:
                    await DailyLimitService(db).ensure_staged_within_limit(user_id, row.created_at)
                except DailyLimitReachedError:
                    await db.rollback()
                    return "refused"
                await db.commit()
                return "stored"

        try:
            return sorted(await asyncio.gather(attempt(), attempt()))
        finally:
            await engine.dispose()

    assert asyncio.run(race()) == ["refused", "stored"]
    assert stored(user_id) == DAILY_UPDATE_LIMIT
