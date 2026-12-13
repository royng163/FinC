from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import RefreshSession, User
from app.auth.security import decode_access_token
from app.auth.service import MISSING_TOKEN, unauthorized
from app.core.database import get_db

bearer_scheme = HTTPBearer(auto_error=False)
DbSession = Annotated[AsyncSession, Depends(get_db)]
BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]


async def get_current_user(credentials: BearerCredentials, db: DbSession) -> User:
    """Resolve the authenticated user and reject revoked or inactive sessions."""
    if credentials is None:
        raise unauthorized("Missing access token", code=MISSING_TOKEN)
    claims = decode_access_token(credentials.credentials)
    session = await db.get(RefreshSession, claims.session_id)
    if session is None or session.revoked_at is not None or session.user_id != claims.user_id:
        raise unauthorized("Invalid or expired token")
    user = await db.get(User, claims.user_id)
    if user is None or not user.is_active:
        raise unauthorized("Invalid or expired token")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
