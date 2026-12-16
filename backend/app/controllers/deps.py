from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.controllers.auth_cookies import ACCESS_COOKIE, is_web_client
from app.db import get_async_db
from app.models import User
from app.services.auth_service import AuthService

bearer = HTTPBearer(auto_error=False)


def get_auth_service(db: Annotated[AsyncSession, Depends(get_async_db)]) -> AuthService:
    return AuthService(db)


async def get_current_user(
    request: Request,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    auth: Annotated[AuthService, Depends(get_auth_service)],
) -> User:
    # Native: Authorization header. Web: httpOnly cookie, only with the X-Client header.
    if creds:
        token = creds.credentials
    elif is_web_client(request):
        token = request.cookies.get(ACCESS_COOKIE)
    else:
        token = None
    user = await auth.user_from_access_token(token) if token else None
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    return user


def require_admin(user: Annotated[User, Depends(get_current_user)]) -> User:
    """The signed-in user, if they are the admin (ADMIN_USER_ID); else 403."""
    if settings.admin_user_id is None or user.id != settings.admin_user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin access denied")
    return user
