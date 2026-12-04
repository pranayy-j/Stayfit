"""Read a user's food log: one day's entries, and which days of a month have any."""

import uuid
from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import EatingTrackerEntry
from app.repositories.eating_tracker_repository import EatingTrackerRepository


class FoodLogService:
    def __init__(self, db: AsyncSession) -> None:
        self.repo = EatingTrackerRepository(db)

    async def day(self, user_id: uuid.UUID, day: date) -> list[EatingTrackerEntry]:
        """Foods eaten on `day`, in the local date where each was eaten, earliest first."""
        return await self.repo.get_for_day(user_id, day)

    async def logged_dates(self, user_id: uuid.UUID, year: int, month: int) -> list[date]:
        """Dates in the month with at least one food logged."""
        start = date(year, month, 1)
        end = date(year + month // 12, month % 12 + 1, 1)
        return await self.repo.get_dates_with_entries(user_id, start, end)
