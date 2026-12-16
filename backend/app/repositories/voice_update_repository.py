import uuid
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import VoiceUpdate


class VoiceUpdateRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def add(self, voice_update: VoiceUpdate) -> VoiceUpdate:
        """Stage a new voice update and flush so DB defaults and constraints apply now."""
        self.db.add(voice_update)
        await self.db.flush()
        return voice_update

    async def count_created_between(
        self, user_id: uuid.UUID, start: datetime, end: datetime
    ) -> int:
        """The user's voice updates stored in [start, end)."""
        return await self.db.scalar(
            select(func.count())
            .select_from(VoiceUpdate)
            .where(
                VoiceUpdate.user_id == user_id,
                VoiceUpdate.created_at >= start,
                VoiceUpdate.created_at < end,
            )
        )

    async def set_food_logging_status(self, voice_update_id: uuid.UUID, status: str) -> None:
        await self.db.execute(
            update(VoiceUpdate)
            .where(VoiceUpdate.id == voice_update_id)
            .values(food_logging_status=status)
        )
