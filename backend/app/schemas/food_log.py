import uuid
from datetime import date, datetime, timedelta, timezone

from pydantic import BaseModel, Field

from app.models import EatingTrackerEntry


class FoodLogEntry(BaseModel):
    id: uuid.UUID
    food: str = Field(description="The food as the user said it.", examples=["poha"])
    quantity: float = Field(description="The amount as the user said it.", examples=[2])
    unit: str = Field(
        description="The unit as the user said it: an everyday unit, or g, ml and the like.",
        examples=["badi katori"],
    )
    eaten_at: datetime = Field(
        description="When it was eaten, in the UTC offset where it was eaten.",
        examples=["2026-12-03T08:15:00+05:30"],
    )
    meal_type: str = Field(examples=["breakfast"])
    calories: float = Field(examples=[330])
    protein_g: float = Field(examples=[7])
    carbs_g: float = Field(examples=[55])
    fats_g: float = Field(examples=[9])
    fibre_g: float = Field(examples=[3])

    @classmethod
    def from_entry(cls, entry: EatingTrackerEntry) -> "FoodLogEntry":
        offset = timezone(timedelta(minutes=entry.utc_offset_minutes))
        return cls(
            id=entry.id,
            food=entry.food_name_as_said,
            quantity=entry.quantity,
            unit=entry.unit,
            eaten_at=datetime.combine(entry.date_eaten, entry.time_eaten, tzinfo=offset),
            meal_type=entry.meal_type,
            calories=entry.calories,
            protein_g=entry.protein_g,
            carbs_g=entry.carbs_g,
            fats_g=entry.fats_g,
            fibre_g=entry.fibre_g,
        )


class DayResponse(BaseModel):
    date: date
    foods: list[FoodLogEntry] = Field(
        description="Foods logged successfully for this day, earliest first. One per food item."
    )


class LoggedDatesResponse(BaseModel):
    month: str = Field(examples=["2026-12"])
    logged_dates: list[date] = Field(
        description="Days of the month with at least one food logged.",
        examples=[["2026-12-01", "2026-12-03"]],
    )
