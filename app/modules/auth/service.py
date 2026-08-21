import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.apple_auth import (
    AppleTokenError,
    verify_apple_identity_token,
    verify_apple_nonce,
)
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_otp,
    hash_password,
    verify_password,
)
from app.core.exceptions import (
    BadRequestException,
    UnauthorizedException,
    TooManyRequestsException,
)
from app.modules.auth.models import User, OTPCode
from app.modules.auth.schemas import (
    TokenResponse,
    RegisterRequest,
    LoginRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    ResetPasswordRequest,
    ChangePasswordRequest,
)

logger = logging.getLogger(__name__)


class AuthService:
    """Authentication business logic."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def register_user(self, data: RegisterRequest) -> TokenResponse:
        """Register a new user using email or phone + password."""
        # 1. Detect email or phone
        identifier = data.email_telefon_raqami
        is_email = "@" in identifier

        # 2. Check for duplicate
        if is_email:
            result = await self.db.execute(
                select(User).where(User.email == identifier)
            )
            existing_user = result.scalar_one_or_none()
            if existing_user:
                raise BadRequestException(
                    detail="Ushbu email orqali allaqachon ro'yxatdan o'tilgan.",
                    error_code="EMAIL_ALREADY_EXISTS",
                )
        else:
            result = await self.db.execute(
                select(User).where(User.phone == identifier)
            )
            existing_user = result.scalar_one_or_none()
            if existing_user:
                raise BadRequestException(
                    detail="Ushbu telefon raqam orqali allaqachon ro'yxatdan o'tilgan.",
                    error_code="PHONE_ALREADY_EXISTS",
                )

        # 3. Parse full name
        first_name = None
        last_name = None
        if data.full_name:
            parts = data.full_name.strip().split(maxsplit=1)
            if len(parts) == 2:
                first_name, last_name = parts
            else:
                first_name = parts[0]

        # 4. Hash password
        h_password = hash_password(data.password)

        # 5. Create user
        user = User(
            email=identifier if is_email else None,
            phone=None if is_email else identifier,
            first_name=first_name,
            last_name=last_name,
            hashed_password=h_password,
            is_verified=True,
        )
        self.db.add(user)
        await self.db.flush()

        logger.info(f"New user registered: {identifier}")

        # Update last login
        user.last_login = datetime.now(timezone.utc)
        await self.db.flush()

        # Generate tokens
        access_token = create_access_token(
            user_id=str(user.id),
            extra_claims={"role": user.role},
        )
        refresh_token = create_refresh_token(user_id=str(user.id))

        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            is_new_user=True,
        )

    async def login_user(self, data: LoginRequest) -> TokenResponse:
        """Authenticate user using email or phone + password."""
        identifier = data.login
        is_email = "@" in identifier

        # Find user
        if is_email:
            result = await self.db.execute(
                select(User).where(User.email == identifier)
            )
        else:
            result = await self.db.execute(
                select(User).where(User.phone == identifier)
            )
        
        user = result.scalar_one_or_none()
        if not user:
            raise BadRequestException(
                detail="Login yoki parol noto'g'ri.",
                error_code="INVALID_CREDENTIALS",
            )

        if not user.hashed_password:
            raise BadRequestException(
                detail="Parol o'rnatilmagan. Iltimos Google/Apple orqali kiring.",
                error_code="PASSWORD_NOT_SET",
            )

        # Verify password
        if not verify_password(data.password, user.hashed_password):
            raise BadRequestException(
                detail="Login yoki parol noto'g'ri.",
                error_code="INVALID_CREDENTIALS",
            )

        if not user.is_active:
            raise UnauthorizedException(
                detail="User account is deactivated.",
                error_code="USER_DEACTIVATED",
            )

        # Update last login
        user.last_login = datetime.now(timezone.utc)
        await self.db.flush()

        # Generate tokens
        access_token = create_access_token(
            user_id=str(user.id),
            extra_claims={"role": user.role},
        )
        refresh_token = create_refresh_token(user_id=str(user.id))

        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            is_new_user=False,
        )

    async def forgot_password(self, data: ForgotPasswordRequest) -> ForgotPasswordResponse:
        """Step 1: Verify identifier exists and return a reset token."""
        identifier = data.login
        is_email = "@" in identifier

        if is_email:
            result = await self.db.execute(select(User).where(User.email == identifier))
        else:
            result = await self.db.execute(select(User).where(User.phone == identifier))

        user = result.scalar_one_or_none()
        if not user:
            raise BadRequestException(
                detail="Ushbu email yoki telefon raqam bilan foydalanuvchi topilmadi.",
                error_code="USER_NOT_FOUND",
            )

        # Generate a short-lived reset token (15 min)
        reset_token = create_access_token(
            user_id=str(user.id),
            extra_claims={"type": "password_reset"},
        )

        logger.info(f"Password reset requested for: {identifier}")

        return ForgotPasswordResponse(
            message="Parolni tiklash tokeni yaratildi. Yangi parolingizni kiriting.",
            reset_token=reset_token,
            expires_in=15 * 60,  # 15 minutes
        )

    async def reset_password(self, data: ResetPasswordRequest) -> dict:
        """Step 2: Verify reset token and set new password."""
        payload = decode_token(data.reset_token)
        if not payload:
            raise UnauthorizedException(
                detail="Noto'g'ri yoki muddati o'tgan token.",
                error_code="INVALID_RESET_TOKEN",
            )

        if payload.get("type") != "password_reset":
            raise UnauthorizedException(
                detail="Token turi noto'g'ri.",
                error_code="INVALID_TOKEN_TYPE",
            )

        user_id = payload.get("sub")
        user = await self._get_user_by_id(user_id)
        if not user:
            raise UnauthorizedException(
                detail="Foydalanuvchi topilmadi.",
                error_code="USER_NOT_FOUND",
            )

        # Update password
        user.hashed_password = hash_password(data.new_password)
        await self.db.flush()

        logger.info(f"Password reset completed for user: {user_id}")

        return {"message": "Parol muvaffaqiyatli yangilandi. Tizimga kiring."}

    async def change_password(self, user: User, data: ChangePasswordRequest) -> dict:
        """Change user password after verifying current password."""
        if not user.hashed_password:
            raise BadRequestException(
                detail="Sizda hali parol o'rnatilmagan (Google yoki Apple orqali kirgan bo'lishingiz mumkin).",
                error_code="PASSWORD_NOT_SET",
            )

        # Verify current password
        if not verify_password(data.current_password, user.hashed_password):
            raise BadRequestException(
                detail="Joriy parol noto'g'ri.",
                error_code="INCORRECT_CURRENT_PASSWORD",
            )

        # Update to new password
        user.hashed_password = hash_password(data.new_password)
        await self.db.flush()

        logger.info(f"Password changed for user: {user.id}")
        return {"message": "Parol muvaffaqiyatli o'zgartirildi."}

    async def send_otp(self, phone: str) -> dict:
        """Send OTP code to phone number.

        Returns dict with message and expiry info.
        """
        # Check for existing unexpired OTP (cooldown)
        existing_otp = await self._get_active_otp(phone)
        if existing_otp:
            # Check if cooldown period hasn't passed
            created_at = existing_otp.created_at
            if created_at.tzinfo is not None:
                created_at = created_at.replace(tzinfo=None)
            now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
            time_since_created = (now_naive - created_at).total_seconds()
            if time_since_created < 60:  # 60 seconds between OTPs
                remaining = int(60 - time_since_created)
                raise TooManyRequestsException(
                    detail=f"Please wait {remaining} seconds before requesting a new code."
                )

        # Generate OTP
        code = generate_otp()

        # In DEBUG mode, use a fixed code for testing
        if settings.DEBUG:
            code = "123456"
            logger.info(f"DEBUG OTP for {phone}: {code}")

        # Save OTP to database
        otp = OTPCode(
            phone=phone,
            code=code,
            expires_at=datetime.now(timezone.utc)
            + timedelta(seconds=settings.OTP_EXPIRE_SECONDS),
        )
        self.db.add(otp)
        await self.db.flush()

        # Send SMS (skip in debug mode)
        if not settings.DEBUG:
            await self._send_sms(phone, code)

        return {
            "message": "OTP code sent successfully",
            "expires_in": settings.OTP_EXPIRE_SECONDS,
            "phone": phone,
        }

    async def verify_otp(
        self,
        phone: str,
        code: str,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
    ) -> TokenResponse:
        """Verify OTP and return tokens.

        If user doesn't exist, creates a new user (requires first_name).
        """
        # Get active OTP
        otp = await self._get_active_otp(phone)
        if not otp:
            raise BadRequestException(
                detail="No active OTP found. Please request a new code.",
                error_code="OTP_NOT_FOUND",
            )

        # Check attempts
        if otp.attempts >= settings.OTP_MAX_ATTEMPTS:
            raise TooManyRequestsException(
                detail="Too many failed attempts. Please request a new code."
            )

        expires_at = otp.expires_at
        if expires_at.tzinfo is not None:
            expires_at = expires_at.replace(tzinfo=None)
        now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
        if now_naive > expires_at:
            raise BadRequestException(
                detail="OTP code has expired. Please request a new code.",
                error_code="OTP_EXPIRED",
            )

        # Verify code
        if otp.code != code:
            otp.attempts += 1
            await self.db.flush()
            remaining = settings.OTP_MAX_ATTEMPTS - otp.attempts
            raise BadRequestException(
                detail=f"Invalid OTP code. {remaining} attempts remaining.",
                error_code="OTP_INVALID",
            )

        # Mark OTP as used
        otp.is_used = True
        await self.db.flush()

        # Find or create user
        user = await self._get_user_by_phone(phone)
        is_new_user = False

        if not user:
            # New user — first_name is required
            if not first_name:
                raise BadRequestException(
                    detail="First name is required for new users.",
                    error_code="FIRST_NAME_REQUIRED",
                )
            user = User(
                phone=phone,
                first_name=first_name,
                last_name=last_name,
            )
            self.db.add(user)
            await self.db.flush()
            is_new_user = True
            logger.info(f"New user registered: {phone}")

        # Update last login
        user.last_login = datetime.now(timezone.utc)
        await self.db.flush()

        # Generate tokens
        access_token = create_access_token(
            user_id=str(user.id),
            extra_claims={"role": user.role},
        )
        refresh_token = create_refresh_token(user_id=str(user.id))

        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            is_new_user=is_new_user,
        )

    async def refresh_tokens(self, refresh_token: str) -> TokenResponse:
        """Refresh access token using refresh token."""
        payload = decode_token(refresh_token)
        if not payload:
            raise UnauthorizedException(
                detail="Invalid refresh token.",
                error_code="INVALID_REFRESH_TOKEN",
            )

        if payload.get("type") != "refresh":
            raise UnauthorizedException(
                detail="Invalid token type.",
                error_code="INVALID_TOKEN_TYPE",
            )

        user_id = payload.get("sub")
        user = await self._get_user_by_id(user_id)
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

        # Generate new tokens
        new_access_token = create_access_token(
            user_id=str(user.id),
            extra_claims={"role": user.role},
        )
        new_refresh_token = create_refresh_token(user_id=str(user.id))

        return TokenResponse(
            access_token=new_access_token,
            refresh_token=new_refresh_token,
            expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )

    # --- Private helper methods ---

    async def _get_active_otp(self, phone: str) -> Optional[OTPCode]:
        """Get the most recent active (unused, unexpired) OTP for a phone."""
        result = await self.db.execute(
            select(OTPCode)
            .where(
                and_(
                    OTPCode.phone == phone,
                    OTPCode.is_used == False,
                    OTPCode.expires_at > datetime.now(timezone.utc),
                )
            )
            .order_by(OTPCode.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def _get_user_by_phone(self, phone: str) -> Optional[User]:
        """Get user by phone number."""
        result = await self.db.execute(
            select(User).where(User.phone == phone)
        )
        return result.scalar_one_or_none()

    async def _get_user_by_id(self, user_id: str) -> Optional[User]:
        """Get user by ID."""
        import uuid
        try:
            user_uuid = uuid.UUID(user_id) if isinstance(user_id, str) else user_id
        except ValueError:
            return None
        result = await self.db.execute(
            select(User).where(User.id == user_uuid)
        )
        return result.scalar_one_or_none()

    async def _send_sms(self, phone: str, code: str):
        """Send SMS via provider (Eskiz.uz).

        TODO: Implement actual SMS sending.
        """
        message = f"Gloubex: Tasdiqlash kodi: {code}. 3 daqiqa amal qiladi."
        logger.info(f"Sending SMS to {phone}: {message}")
        # TODO: Implement Eskiz.uz API integration

    async def google_auth(self, id_token: str, phone: Optional[str] = None) -> TokenResponse:
        """Authenticate user using Google ID Token."""
        # 1. Verify ID token
        if settings.DEBUG and id_token.startswith("mock_"):
            # Mock authentication in debug/test environment
            # format: mock_google_<google_id>_<email>_<first_name>_<last_name>
            parts = id_token.split("_")
            google_id = parts[2] if len(parts) > 2 else "mock_google_id_123"
            email = parts[3] if len(parts) > 3 else "mock@gmail.com"
            first_name = parts[4] if len(parts) > 4 else "Google"
            last_name = parts[5] if len(parts) > 5 else "User"
        else:
            try:
                import httpx
                async with httpx.AsyncClient() as client:
                    response = await client.get(
                        f"https://oauth2.googleapis.com/tokeninfo?id_token={id_token}"
                    )
                    if response.status_code != 200:
                        raise BadRequestException("Invalid Google ID Token", error_code="INVALID_GOOGLE_TOKEN")
                    payload = response.json()
                    
                    google_id = payload.get("sub")
                    email = payload.get("email")
                    first_name = payload.get("given_name", "Google")
                    last_name = payload.get("family_name", "User")
            except Exception as e:
                logger.error(f"Google token verification failed: {e}")
                raise BadRequestException("Failed to verify Google Token", error_code="GOOGLE_VERIFICATION_FAILED")

        # 2. Check if user already exists by google_id
        result = await self.db.execute(
            select(User).where(User.google_id == google_id)
        )
        user = result.scalar_one_or_none()

        is_new_user = False
        if not user:
            # Check by email
            if email:
                result = await self.db.execute(
                    select(User).where(User.email == email)
                )
                user = result.scalar_one_or_none()
                if user:
                    user.google_id = google_id
                    await self.db.flush()

        if not user:
            if phone:
                from app.modules.auth.schemas import validate_phone
                try:
                    phone = validate_phone(phone)
                    result = await self.db.execute(
                        select(User).where(User.phone == phone)
                    )
                    existing_by_phone = result.scalar_one_or_none()
                    if existing_by_phone:
                        user = existing_by_phone
                        user.google_id = google_id
                        if not user.email:
                            user.email = email
                        await self.db.flush()
                except ValueError:
                    pass

            if not user:
                user = User(
                    phone=phone,
                    first_name=first_name or "Google",
                    last_name=last_name or "Foydalanuvchisi",
                    email=email,
                    google_id=google_id,
                    is_verified=True,
                )
                self.db.add(user)
                await self.db.flush()
                is_new_user = True

        # Update last login
        user.last_login = datetime.now(timezone.utc)
        await self.db.flush()

        # Generate tokens
        access_token = create_access_token(
            user_id=str(user.id),
            extra_claims={"role": user.role},
        )
        refresh_token = create_refresh_token(user_id=str(user.id))

        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            is_new_user=is_new_user,
        )

    async def apple_auth(
        self,
        identity_token: str,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        phone: Optional[str] = None,
        raw_nonce: Optional[str] = None,
    ) -> TokenResponse:
        """Authenticate user using Apple Identity Token."""
        # 1. Verify token
        if settings.DEBUG and identity_token.startswith("mock_"):
            # Mock authentication in debug/test environment
            # format: mock_apple_<apple_id>_<email>
            parts = identity_token.split("_")
            apple_id = parts[2] if len(parts) > 2 else "mock_apple_id_123"
            email = parts[3] if len(parts) > 3 else "mock@apple.com"
        else:
            # Full cryptographic verification: Apple's RS256 signature, the
            # issuer, our own client ID as the audience, and expiry. Anything
            # less lets a caller mint their own token and log in as anyone —
            # see app/core/apple_auth.py.
            try:
                claims = await verify_apple_identity_token(
                    identity_token,
                    settings.apple_client_ids,
                )
                verify_apple_nonce(claims.get("nonce"), raw_nonce)
            except AppleTokenError as e:
                logger.warning(f"Apple token verification failed: {e}")
                raise BadRequestException(
                    "Failed to verify Apple Token",
                    error_code="APPLE_VERIFICATION_FAILED",
                )

            apple_id = claims.get("sub")
            if not apple_id:
                logger.warning("Apple token verified but carries no 'sub' claim")
                raise BadRequestException(
                    "Failed to verify Apple Token",
                    error_code="APPLE_VERIFICATION_FAILED",
                )
            # Absent on repeat sign-ins when the user hid their address, and
            # a @privaterelay.appleid.com alias when they chose to hide it.
            email = claims.get("email")

        # 2. Check if user already exists by apple_id
        result = await self.db.execute(
            select(User).where(User.apple_id == apple_id)
        )
        user = result.scalar_one_or_none()

        is_new_user = False
        if not user:
            # Check by email
            if email:
                result = await self.db.execute(
                    select(User).where(User.email == email)
                )
                user = result.scalar_one_or_none()
                if user:
                    user.apple_id = apple_id
                    await self.db.flush()

        if not user:
            if phone:
                from app.modules.auth.schemas import validate_phone
                try:
                    phone = validate_phone(phone)
                    result = await self.db.execute(
                        select(User).where(User.phone == phone)
                    )
                    existing_by_phone = result.scalar_one_or_none()
                    if existing_by_phone:
                        user = existing_by_phone
                        user.apple_id = apple_id
                        if not user.email:
                            user.email = email
                        await self.db.flush()
                except ValueError:
                    pass

            if not user:
                user = User(
                    phone=phone,
                    first_name=first_name or "Apple",
                    last_name=last_name or "Foydalanuvchisi",
                    email=email,
                    apple_id=apple_id,
                    is_verified=True,
                )
                self.db.add(user)
                await self.db.flush()
                is_new_user = True

        # Update last login
        user.last_login = datetime.now(timezone.utc)
        await self.db.flush()

        # Generate tokens
        access_token = create_access_token(
            user_id=str(user.id),
            extra_claims={"role": user.role},
        )
        refresh_token = create_refresh_token(user_id=str(user.id))

        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            is_new_user=is_new_user,
        )

