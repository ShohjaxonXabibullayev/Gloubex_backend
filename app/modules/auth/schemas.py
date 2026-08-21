from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, model_validator
import re
import uuid


def validate_email_or_phone(value: str) -> str:
    """Validate and normalize email or phone number."""
    cleaned = value.strip()
    if "@" in cleaned:
        if not re.match(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$", cleaned):
            raise ValueError("Email noto'g'ri formatda kiritildi. Masalan: misol@gmail.com")
        return cleaned.lower()
    else:
        return validate_phone(cleaned)


def validate_phone(phone: str) -> str:
    """Validate and normalize phone number to +998XXXXXXXXX format."""
    # Remove spaces, dashes, parentheses
    cleaned = re.sub(r"[\s\-\(\)]", "", phone)

    # Add + prefix if missing
    if not cleaned.startswith("+"):
        if cleaned.startswith("998"):
            cleaned = f"+{cleaned}"
        elif cleaned.startswith("8") and len(cleaned) == 10:
            cleaned = f"+998{cleaned[1:]}"
        else:
            cleaned = f"+998{cleaned}"

    # Validate format
    if not re.match(r"^\+998\d{9}$", cleaned):
        raise ValueError("Invalid phone number. Expected format: +998XXXXXXXXX")

    return cleaned


class SendOTPRequest(BaseModel):
    """Request to send OTP code."""
    phone: str = Field(
        ...,
        description="Phone number in format +998XXXXXXXXX",
        examples=["+998901234567"],
    )

    def model_post_init(self, __context):
        self.phone = validate_phone(self.phone)


class VerifyOTPRequest(BaseModel):
    """Request to verify OTP and login/register."""
    phone: str = Field(..., description="Phone number")
    code: str = Field(
        ...,
        min_length=6,
        max_length=6,
        description="6-digit OTP code",
    )
    first_name: Optional[str] = Field(
        None,
        min_length=2,
        max_length=100,
        description="First name (required for new users)",
    )
    last_name: Optional[str] = Field(
        None,
        max_length=100,
        description="Last name (optional)",
    )

    def model_post_init(self, __context):
        self.phone = validate_phone(self.phone)


class RefreshTokenRequest(BaseModel):
    """Request to refresh access token."""
    refresh_token: str


class TokenResponse(BaseModel):
    """Authentication token response."""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds
    is_new_user: bool = False


class UserResponse(BaseModel):
    """Public user profile response."""
    id: uuid.UUID
    phone: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    avatar_url: Optional[str] = None
    region: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    market: Optional[str] = None
    shop_number: Optional[str] = None
    rating: float = 0.0
    reviews_count: int = 0
    is_verified: bool = False
    identity_status: str = "unverified"
    created_at: datetime

    model_config = {"from_attributes": True}


class UserUpdateRequest(BaseModel):
    """Request to update user profile."""
    first_name: Optional[str] = Field(None, min_length=2, max_length=100)
    last_name: Optional[str] = Field(None, max_length=100)
    phone: Optional[str] = Field(None, max_length=20)
    region: Optional[str] = Field(None, max_length=100)
    city: Optional[str] = Field(None, max_length=100)
    country: Optional[str] = Field(None, max_length=100)
    market: Optional[str] = Field(None, max_length=100)
    shop_number: Optional[str] = Field(None, max_length=50)


class GoogleAuthRequest(BaseModel):
    """Google Sign-In request."""
    id_token: str
    phone: Optional[str] = None


class AppleAuthRequest(BaseModel):
    """Apple Sign-In request."""
    identity_token: str
    authorization_code: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None
    # Unhashed nonce for this sign-in attempt. The client sends its SHA-256 to
    # Apple, so recomputing the hash here proves the token is not a replay.
    # Optional because app versions already on users' phones do not send it.
    raw_nonce: Optional[str] = None


class RegisterRequest(BaseModel):
    """Request schema for password-based registration."""
    email_telefon_raqami: str = Field(
        ...,
        description="Email manzili yoki telefon raqami (+998 xx xxx xx xx)",
        examples=["+998901234567", "user@gmail.com"],
    )
    full_name: Optional[str] = Field(
        "",
        max_length=200,
        description="Foydalanuvchining to'liq ismi",
    )
    password: str = Field(
        ...,
        min_length=8,
        description="Parol (kamida 8 ta belgi)",
    )
    password_confirm: str = Field(
        ...,
        description="Parolni tasdiqlash",
    )

    def model_post_init(self, __context):
        self.email_telefon_raqami = validate_email_or_phone(self.email_telefon_raqami)

    @model_validator(mode="after")
    def verify_passwords_match(self) -> "RegisterRequest":
        if self.password != self.password_confirm:
            raise ValueError("Parollar mos kelmadi.")
        if not re.match(r"^(?=.*[A-Za-z])(?=.*\d).{8,}$", self.password):
            raise ValueError("Parol kamida 8 belgi, bitta harf va bitta raqam bo'lishi kerak.")
        return self


class LoginRequest(BaseModel):
    """Request schema for password-based login."""
    login: str = Field(
        ...,
        description="Email manzili yoki telefon raqami",
        examples=["+998901234567", "user@gmail.com"],
    )
    password: str = Field(
        ...,
        description="Parol",
    )

    def model_post_init(self, __context):
        self.login = validate_email_or_phone(self.login)


class ForgotPasswordRequest(BaseModel):
    """Request schema for forgot password (step 1)."""
    login: str = Field(
        ...,
        description="Email manzili yoki telefon raqami",
        examples=["+998901234567", "user@gmail.com"],
    )

    def model_post_init(self, __context):
        self.login = validate_email_or_phone(self.login)


class ResetPasswordRequest(BaseModel):
    """Request schema for reset password (step 2)."""
    reset_token: str = Field(
        ...,
        description="Parolni tiklash tokeni (forgot-password dan olingan)",
    )
    new_password: str = Field(
        ...,
        min_length=8,
        description="Yangi parol (kamida 8 ta belgi)",
    )
    new_password_confirm: str = Field(
        ...,
        description="Yangi parolni tasdiqlash",
    )

    @model_validator(mode="after")
    def verify_passwords_match(self) -> "ResetPasswordRequest":
        if self.new_password != self.new_password_confirm:
            raise ValueError("Parollar mos kelmadi.")
        if not re.match(r"^(?=.*[A-Za-z])(?=.*\d).{8,}$", self.new_password):
            raise ValueError("Parol kamida 8 belgi, bitta harf va bitta raqam bo'lishi kerak.")
        return self


class ForgotPasswordResponse(BaseModel):
    """Response for forgot password request."""
    message: str
    reset_token: str  # In production, send via SMS/email; for MVP return directly
    expires_in: int  # seconds


class ChangePasswordRequest(BaseModel):
    """Request schema to change user password."""
    current_password: str = Field(
        ...,
        description="Joriy parol",
    )
    new_password: str = Field(
        ...,
        min_length=8,
        description="Yangi parol (kamida 8 ta belgi)",
    )
    new_password_confirm: str = Field(
        ...,
        description="Yangi parolni tasdiqlash",
    )

    @model_validator(mode="after")
    def verify_passwords_match(self) -> "ChangePasswordRequest":
        if self.new_password != self.new_password_confirm:
            raise ValueError("Yangi parollar mos kelmadi.")
        if not re.match(r"^(?=.*[A-Za-z])(?=.*\d).{8,}$", self.new_password):
            raise ValueError("Parol kamida 8 belgi, bitta harf va bitta raqam bo'lishi kerak.")
        return self
