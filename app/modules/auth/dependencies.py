from typing import Optional

from fastapi import Depends, Header
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.core.security import decode_token
from app.core.exceptions import UnauthorizedException, ForbiddenException
from app.modules.auth.models import User


async def get_current_user(
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Dependency to get the current authenticated user from JWT token."""
    if not authorization:
        raise UnauthorizedException(
            detail="Authorization header is required.",
            error_code="MISSING_AUTH_HEADER",
        )

    # Extract token from "Bearer <token>"
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise UnauthorizedException(
            detail="Invalid authorization header format. Expected: Bearer <token>",
            error_code="INVALID_AUTH_FORMAT",
        )

    token = parts[1]
    payload = decode_token(token)
    if not payload:
        raise UnauthorizedException(
            detail="Invalid or expired token.",
            error_code="INVALID_TOKEN",
        )

    if payload.get("type") != "access":
        raise UnauthorizedException(
            detail="Invalid token type. Expected access token.",
            error_code="INVALID_TOKEN_TYPE",
        )

    user_id = payload.get("sub")
    if not user_id:
        raise UnauthorizedException(
            detail="Invalid token payload.",
            error_code="INVALID_TOKEN_PAYLOAD",
        )

    import uuid
    try:
        user_uuid = uuid.UUID(user_id) if isinstance(user_id, str) else user_id
    except ValueError:
        raise UnauthorizedException(
            detail="Invalid user ID format in token.",
            error_code="INVALID_USER_ID",
        )

    # Fetch user from database
    result = await db.execute(
        select(User).where(User.id == user_uuid)
    )
    user = result.scalar_one_or_none()

    if not user:
        raise UnauthorizedException(
            detail="User not found.",
            error_code="USER_NOT_FOUND",
        )

    if not user.is_active:
        raise UnauthorizedException(
            detail="User account is deactivated.",
            error_code="USER_DEACTIVATED",
        )

    return user


async def get_optional_user(
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
) -> Optional[User]:
    """Dependency to optionally get the current user (for public endpoints)."""
    if not authorization:
        return None

    try:
        return await get_current_user(authorization=authorization, db=db)
    except UnauthorizedException:
        return None


def require_role(*roles: str):
    """Dependency factory to require specific user roles."""

    async def _check_role(
        current_user: User = Depends(get_current_user),
    ) -> User:
        if current_user.role not in roles:
            raise ForbiddenException(
                detail=f"This action requires one of these roles: {', '.join(roles)}",
                error_code="INSUFFICIENT_ROLE",
            )
        return current_user

    return _check_role


require_admin = require_role("admin", "super_admin")

