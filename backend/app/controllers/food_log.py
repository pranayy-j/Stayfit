from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.deps import get_current_user
from app.db import get_async_db
from app.models import User
from app.schemas.common import UNAUTHORIZED
from app.schemas.food_log import DayResponse, FoodLogEntry, LoggedDatesResponse
from app.services.food_log_service import FoodLogService

router = APIRouter(prefix="/v1", tags=["food log"])


def get_food_log_service(db: Annotated[AsyncSession, Depends(get_async_db)]) -> FoodLogService:
    return FoodLogService(db)


@router.get("/days", response_model=LoggedDatesResponse, responses=UNAUTHORIZED)
async def logged_dates(
    month: Annotated[
        str, Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$", description="YYYY-MM", examples=["2026-12"])
    ],
    user: Annotated[User, Depends(get_current_user)],
    service: Annotated[FoodLogService, Depends(get_food_log_service)],
) -> LoggedDatesResponse:
    year, month_number = (int(part) for part in month.split("-"))
    dates = await service.logged_dates(user.id, year, month_number)
    return LoggedDatesResponse(month=month, logged_dates=dates)


@router.get("/days/{day}", response_model=DayResponse, responses=UNAUTHORIZED)
async def day(
    day: date,
    user: Annotated[User, Depends(get_current_user)],
    service: Annotated[FoodLogService, Depends(get_food_log_service)],
) -> DayResponse:
    entries = await service.day(user.id, day)
    return DayResponse(date=day, foods=[FoodLogEntry.from_entry(e) for e in entries])
