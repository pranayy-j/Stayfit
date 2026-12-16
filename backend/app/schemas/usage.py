from datetime import datetime

from pydantic import BaseModel, Field


class DailyUsageResponse(BaseModel):
    is_premium: bool = Field(description="Premium users have no daily limit.")
    used: int = Field(description="Voice updates stored today, in the user's timezone.")
    limit: int | None = Field(description="Voice updates allowed per day; null for premium.")
    resets_at: datetime = Field(description="The user's next local midnight (UTC).")
