"""Print a short-lived access token for the admin, to call the admin endpoints with curl.

    uv run python -m scripts.admin_token

Signed with JWT_SECRET from the environment, so run it with the same settings as the server.
"""

from app.config import settings
from app.services.token_service import create_access_token

if __name__ == "__main__":
    if settings.admin_user_id is None:
        raise SystemExit("ADMIN_USER_ID is not set")
    print(create_access_token(settings.admin_user_id))
