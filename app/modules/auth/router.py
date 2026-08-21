from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.core.pagination import APIResponse
from app.modules.auth.service import AuthService
from app.modules.auth.schemas import (
    RegisterRequest,
    LoginRequest,
    RefreshTokenRequest,
    TokenResponse,
    GoogleAuthRequest,
    AppleAuthRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    ResetPasswordRequest,
    ChangePasswordRequest,
)
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=TokenResponse,
    summary="Register a new user",
    description="Register a new user with full name, email or phone, password, and password confirm.",
)
async def register(
    request: RegisterRequest,
    db: AsyncSession = Depends(get_db),
):
    """Register a new user using password authentication."""
    service = AuthService(db)
    return await service.register_user(request)


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Login user",
    description="Authenticate user with email or phone and password, returning JWT tokens.",
)
async def login(
    request: LoginRequest,
    db: AsyncSession = Depends(get_db),
):
    """Login user using password authentication."""
    service = AuthService(db)
    return await service.login_user(request)


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Refresh access token",
    description="Get new access and refresh tokens using a valid refresh token.",
)
async def refresh_token(
    request: RefreshTokenRequest,
    db: AsyncSession = Depends(get_db),
):
    """Refresh authentication tokens."""
    service = AuthService(db)
    return await service.refresh_tokens(refresh_token=request.refresh_token)


@router.post(
    "/forgot-password",
    response_model=ForgotPasswordResponse,
    summary="Forgot Password (1-qadam)",
    description="Email yoki telefon raqamni tekshiradi va parolni tiklash tokenini qaytaradi.",
)
async def forgot_password(
    request: ForgotPasswordRequest,
    db: AsyncSession = Depends(get_db),
):
    """Request password reset token."""
    service = AuthService(db)
    return await service.forgot_password(request)


@router.post(
    "/reset-password",
    response_model=dict,
    summary="Reset Password (2-qadam)",
    description="Reset token va yangi parol bilan parolni yangilaydi.",
)
async def reset_password(
    request: ResetPasswordRequest,
    db: AsyncSession = Depends(get_db),
):
    """Reset user password using reset token."""
    service = AuthService(db)
    return await service.reset_password(request)


@router.post(
    "/change-password",
    response_model=dict,
    summary="Change User Password",
    description="Verify current password and set new password for the current user.",
)
async def change_password(
    request: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Change user password."""
    service = AuthService(db)
    return await service.change_password(current_user, request)


@router.post(
    "/logout",
    response_model=APIResponse,
    summary="Logout",
    description="Invalidate the current session (client should discard tokens).",
)
async def logout(
    current_user: User = Depends(get_current_user),
):
    """Logout current user.

    Note: With JWT, actual invalidation requires a token blacklist (Redis).
    For MVP, the client simply discards tokens.
    """
    return APIResponse(message="Logged out successfully")


@router.post(
    "/google",
    response_model=TokenResponse,
    summary="Google Sign-In",
    description="Authenticate user using Google ID Token.",
)
async def google_auth(
    request: GoogleAuthRequest,
    db: AsyncSession = Depends(get_db),
):
    """Google Sign-In."""
    service = AuthService(db)
    return await service.google_auth(
        id_token=request.id_token,
        phone=request.phone,
    )


@router.post(
    "/apple",
    response_model=TokenResponse,
    summary="Apple Sign-In",
    description="Authenticate user using Apple Identity Token.",
)
async def apple_auth(
    request: AppleAuthRequest,
    db: AsyncSession = Depends(get_db),
):
    """Apple Sign-In."""
    service = AuthService(db)
    return await service.apple_auth(
        identity_token=request.identity_token,
        first_name=request.first_name,
        last_name=request.last_name,
        phone=request.phone,
        raw_nonce=request.raw_nonce,
    )

