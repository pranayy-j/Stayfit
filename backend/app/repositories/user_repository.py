import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User


class UserRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return await self.db.get(User, user_id)

    async def get_for_update(self, user_id: uuid.UUID) -> User | None:
        """Load the user and lock its row until the transaction ends.

        FOR NO KEY UPDATE: callers take turns, but the lock doesn't clash with the FOR KEY SHARE
        lock a transaction takes on the row by inserting rows that reference it (a plain FOR
        UPDATE would deadlock two such transactions).
        """
        return await self.db.scalar(
            select(User)
            .where(User.id == user_id)
            .with_for_update(key_share=True)
            .execution_options(populate_existing=True)
        )

    async def get_by_email(self, email: str) -> User | None:
        return await self.db.scalar(select(User).where(User.email == email))

    async def add(self, user: User) -> User:
        """Stage a new user and flush so DB constraints (e.g. unique email) fire now."""
        self.db.add(user)
        await self.db.flush()
        return user
