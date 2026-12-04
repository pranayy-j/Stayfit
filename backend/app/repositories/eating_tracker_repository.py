import uuid
from collections.abc import Sequence
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import EatingTrackerEntry


class EatingTrackerRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def add_all(self, entries: Sequence[EatingTrackerEntry]) -> None:
        """Stage the entries and flush so DB constraints apply now."""
        self.db.add_all(entries)
        await self.db.flush()

    async def get_for_day(self, user_id: uuid.UUID, day: date) -> list[EatingTrackerEntry]:
        """The user's entries eaten on `day` (their local date), earliest first."""
        result = await self.db.scalars(
            select(EatingTrackerEntry)
            .where(EatingTrackerEntry.user_id == user_id, EatingTrackerEntry.date_eaten == day)
            .order_by(EatingTrackerEntry.time_eaten, EatingTrackerEntry.created_at)
        )
        return list(result)

    async def get_dates_with_entries(
        self, user_id: uuid.UUID, start: date, end: date
    ) -> list[date]:
        """Distinct local dates in [start, end) on which the user logged something, in order."""
        result = await self.db.scalars(
            select(EatingTrackerEntry.date_eaten)
            .where(
                EatingTrackerEntry.user_id == user_id,
                EatingTrackerEntry.date_eaten >= start,
                EatingTrackerEntry.date_eaten < end,
            )
            .distinct()
            .order_by(EatingTrackerEntry.date_eaten)
        )
        return list(result)
