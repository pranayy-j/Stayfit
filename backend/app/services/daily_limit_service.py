"""The daily limit on voice updates for users without premium.

A voice update counts once it is stored, on the day the server stored it, in the user's own
timezone (midnight to midnight). Transcripts rejected as not about eating are never stored, so
they don't count. Premium users have no limit.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from app.repositories.user_repository import UserRepository
from app.repositories.voice_update_repository import VoiceUpdateRepository
from app.services.local_day import local_day

DAILY_UPDATE_LIMIT = 8


@dataclass(frozen=True)
class DailyUsage:
    is_premium: bool
    used: int
    limit: int | None  # None: premium, no limit
    resets_at: datetime  # the user's next local midnight, in UTC

    @property
    def is_over(self) -> bool:
        return self.limit is not None and self.used > self.limit

    @property
    def is_full(self) -> bool:
        return self.limit is not None and self.used >= self.limit


class DailyLimitReachedError(Exception):
    """The user has used all of today's voice updates."""

    def __init__(self, usage: DailyUsage) -> None:
        super().__init__("daily voice update limit reached")
        self.usage = usage


class DailyLimitService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.voice_updates = VoiceUpdateRepository(db)

    async def usage(self, user: User, now: datetime) -> DailyUsage:
        day = local_day(user.timezone, now)
        used = await self.voice_updates.count_created_between(user.id, day.start, day.end)
        return DailyUsage(
            is_premium=user.is_premium,
            used=used,
            limit=None if user.is_premium else DAILY_UPDATE_LIMIT,
            resets_at=day.end,
        )

    async def ensure_room(self, user: User, now: datetime) -> None:
        """Raise DailyLimitReachedError if one more update would go over the limit.

        A cheap early check, so a full day costs no AI calls; not safe against concurrent
        requests on its own: see ensure_staged_within_limit.
        """
        usage = await self.usage(user, now)
        if usage.is_full:
            raise DailyLimitReachedError(usage)

    async def ensure_staged_within_limit(self, user_id: uuid.UUID, now: datetime) -> None:
        """With the new update staged (flushed, not committed), raise if it went over the limit.

        Locks the user's row until the caller's transaction ends, so concurrent requests from
        one user take turns: each one counts the updates the earlier ones committed.
        """
        # Re-read under the lock: premium or the timezone may have changed since sign-in.
        user = await self.users.get_for_update(user_id)
        if user is None:
            raise LookupError("user not found")
        usage = await self.usage(user, now)
        if usage.is_over:
            raise DailyLimitReachedError(usage)
