from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.deps import get_current_user
from app.db import get_async_db
from app.models import User
from app.schemas.common import UNAUTHORIZED
from app.schemas.usage import DailyUsageResponse
from app.services.daily_limit_service import DailyLimitService

router = APIRouter(prefix="/v1", tags=["usage"])


def get_daily_limit_service(
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> DailyLimitService:
    return DailyLimitService(db)


@router.get("/usage", response_model=DailyUsageResponse, responses=UNAUTHORIZED)
async def usage(
    user: Annotated[User, Depends(get_current_user)],
    service: Annotated[DailyLimitService, Depends(get_daily_limit_service)],
) -> DailyUsageResponse:
    """Today's voice updates against the daily limit, in the user's timezone."""
    result = await service.usage(user, datetime.now(UTC))
    return DailyUsageResponse(
        is_premium=result.is_premium,
        used=result.used,
        limit=result.limit,
        resets_at=result.resets_at,
    )
