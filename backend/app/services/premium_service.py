"""Grant premium (no daily voice update limit) to a user."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from app.repositories.user_repository import UserRepository


class UserNotFoundError(Exception):
    pass


class PremiumService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.users = UserRepository(db)

    async def make_premium(self, user_id: uuid.UUID) -> User:
        """Make the user premium; already premium is fine. Raises UserNotFoundError."""
        user = await self.users.get_by_id(user_id)
        if user is None:
            raise UserNotFoundError
        user.is_premium = True
        await self.db.commit()
        return user
