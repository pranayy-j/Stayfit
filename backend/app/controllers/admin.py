from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.deps import require_admin
from app.db import get_async_db
from app.schemas.admin import MakePremiumRequest
from app.schemas.common import UNAUTHORIZED, ErrorResponse
from app.schemas.user import UserOut
from app.services.premium_service import PremiumService, UserNotFoundError

router = APIRouter(prefix="/v1/admin", tags=["admin"], dependencies=[Depends(require_admin)])


def get_premium_service(db: Annotated[AsyncSession, Depends(get_async_db)]) -> PremiumService:
    return PremiumService(db)


@router.post(
    "/premium",
    response_model=UserOut,
    responses={
        **UNAUTHORIZED,
        403: {"model": ErrorResponse, "description": "Signed-in user isn't the admin"},
        404: {"model": ErrorResponse, "description": "No user with this id"},
    },
)
async def make_premium(
    body: MakePremiumRequest,
    service: Annotated[PremiumService, Depends(get_premium_service)],
) -> UserOut:
    """Make a user premium: no daily voice update limit. Repeating it is harmless."""
    try:
        user = await service.make_premium(body.user_id)
    except UserNotFoundError as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found") from e
    return UserOut.model_validate(user)
