import uuid
from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

# ~250 words of speech.
MAX_TRANSCRIPT_CHARS = 1_500

# 429 detail when a user without premium has used all of today's voice updates.
DAILY_LIMIT_DETAIL = "Daily limit reached"

# 422 detail when JEV judges the transcript not to be an eating update. The FE matches on it.
NOT_EATING_UPDATE_DETAIL = "Not an eating update"


class VoiceUpdateRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    voice_transcript: str = Field(
        alias="voice-transcript",
        min_length=1,
        # Enforced in the controller (413 "Transcript too long") rather than by Pydantic, so the
        # FE gets a clear message; still advertised in the OpenAPI schema.
        json_schema_extra={"maxLength": MAX_TRANSCRIPT_CHARS},
        description=f"What the user said, transcribed. Up to {MAX_TRANSCRIPT_CHARS} characters.",
        examples=["Had two boiled eggs and black coffee for breakfast."],
    )
    timestamp: AwareDatetime = Field(
        description="When the user spoke, ISO-8601 with a UTC offset (e.g. +05:30 or Z).",
        examples=["2026-10-20T07:30:00+05:30"],
    )


class VoiceUpdateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(description="ID of the stored voice update.")
    status: Literal["received"] = "received"
    created_at: datetime = Field(description="When the server stored the update (UTC).")
    is_eating_update: bool = Field(
        description=(
            "Always true: a transcript that isn't an eating update gets a 422 instead. "
            "Kept for compatibility."
        )
    )
    eating_status: Literal["accepted"] | None = Field(
        default=None,
        description=(
            "accepted: at least one food was recognized; calories and macros are logged in the "
            "background after this response, with defaults for any unclear time (the time of "
            "recording) or quantity (one serving). null: no food in it was recognized."
        ),
    )
