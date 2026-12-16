import logging
import math
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.deps import get_current_user
from app.db import get_async_db
from app.models import User
from app.schemas.common import UNAUTHORIZED, ErrorResponse
from app.schemas.voice_update import (
    DAILY_LIMIT_DETAIL,
    MAX_TRANSCRIPT_CHARS,
    NOT_EATING_UPDATE_DETAIL,
    VoiceUpdateRequest,
    VoiceUpdateResponse,
)
from app.services.daily_limit_service import DailyLimitReachedError
from app.services.eating_classifier import ClassificationError, NotEatingUpdateError
from app.services.food_extractor import ExtractionError
from app.services.voice_update_service import VoiceUpdateService, log_food_items_in_background

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1", tags=["voice"])


def get_voice_update_service(
    db: Annotated[AsyncSession, Depends(get_async_db)],
) -> VoiceUpdateService:
    return VoiceUpdateService(db)


@router.post(
    "/voice-update",
    response_model=VoiceUpdateResponse,
    responses={
        **UNAUTHORIZED,
        413: {"model": ErrorResponse, "description": "Transcript too long"},
        422: {
            "model": ErrorResponse,
            "description": (
                f'Not an eating update (detail "{NOT_EATING_UPDATE_DETAIL}"); nothing is stored. '
                "Request validation errors also use 422, with a list as detail."
            ),
        },
        429: {
            "model": ErrorResponse,
            "description": (
                f'Daily limit reached (detail "{DAILY_LIMIT_DETAIL}"); nothing is stored. '
                "Retry-After gives the seconds until the user's local midnight."
            ),
        },
        502: {"model": ErrorResponse, "description": "JEV or Claude call failed"},
    },
)
async def voice_update(
    body: VoiceUpdateRequest,
    user: Annotated[User, Depends(get_current_user)],
    service: Annotated[VoiceUpdateService, Depends(get_voice_update_service)],
    background_tasks: BackgroundTasks,
) -> VoiceUpdateResponse:
    if len(body.voice_transcript) > MAX_TRANSCRIPT_CHARS:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Transcript too long")
    try:
        result = await service.process(user, body.voice_transcript, body.timestamp)
    except DailyLimitReachedError as e:
        seconds = math.ceil((e.usage.resets_at - datetime.now(UTC)).total_seconds())
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            DAILY_LIMIT_DETAIL,
            headers={"Retry-After": str(max(seconds, 1))},
        ) from e
    except NotEatingUpdateError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, NOT_EATING_UPDATE_DETAIL) from e
    except ClassificationError as e:
        logger.exception("JEV classification failed for user %s", user.id)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Transcript classification failed") from e
    except ExtractionError as e:
        logger.exception("Claude food extraction failed for user %s", user.id)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Food extraction failed") from e

    if result.eating_status == "accepted":
        # Runs after the response is sent.
        background_tasks.add_task(log_food_items_in_background, result.id)
    return VoiceUpdateResponse(
        id=result.id,
        created_at=result.created_at,
        is_eating_update=result.is_eating_update,
        eating_status=result.eating_status,
    )
