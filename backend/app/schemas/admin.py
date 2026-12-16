import uuid

from pydantic import BaseModel, Field


class MakePremiumRequest(BaseModel):
    user_id: uuid.UUID = Field(description="The user to make premium.")
