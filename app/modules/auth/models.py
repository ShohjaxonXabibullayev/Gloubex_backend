import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean, Column, DateTime, Enum, Float, Integer,
    String, Text, func, ForeignKey, UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base


class User(Base):
    """User model — both buyers and sellers."""
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    phone = Column(String(20), unique=True, nullable=True, index=True)
    first_name = Column(String(100), nullable=True)
    last_name = Column(String(100), nullable=True)
    email = Column(String(255), unique=True, nullable=True)
    avatar_url = Column(String(500), nullable=True)
    region = Column(String(100), nullable=True)
    city = Column(String(100), nullable=True)
    country = Column(String(100), nullable=True)
    market = Column(String(100), nullable=True)
    shop_number = Column(String(50), nullable=True)
    rating = Column(Float, default=0.0)
    reviews_count = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)
    is_verified = Column(Boolean, default=False)
    role = Column(
        String(20),
        default="user",
        nullable=False,
    )  # user, admin, super_admin
    google_id = Column(String(255), unique=True, nullable=True)
    apple_id = Column(String(255), unique=True, nullable=True)
    hashed_password = Column(String(255), nullable=True)
    last_login = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Verification details
    identity_status = Column(String(20), default="unverified", nullable=False)
    passport_series_number = Column(String(20), nullable=True)
    pinfl = Column(String(14), nullable=True)
    self_photo_url = Column(String(500), nullable=True)
    verification_submitted_at = Column(DateTime(timezone=True), nullable=True)
    verification_reviewed_at = Column(DateTime(timezone=True), nullable=True)
    verification_reject_reason = Column(String(500), nullable=True)

    # Relationships
    listings = relationship("Listing", back_populates="user", lazy="dynamic")
    devices = relationship("Device", back_populates="user", lazy="dynamic")
    seller_wallet = relationship("SellerWallet", back_populates="user", uselist=False)

    def __repr__(self):
        return f"<User {self.phone} ({self.first_name})>"


class Device(Base):
    """User device for push notifications."""
    __tablename__ = "devices"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    device_type = Column(String(20), nullable=False)  # ios, android
    fcm_token = Column(String(500), nullable=False)
    device_info = Column(String(500), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    user = relationship("User", back_populates="devices")


class OTPCode(Base):
    """OTP codes for phone verification."""
    __tablename__ = "otp_codes"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    phone = Column(String(20), nullable=False, index=True)
    code = Column(String(10), nullable=False)
    attempts = Column(Integer, default=0)
    is_used = Column(Boolean, default=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class Follower(Base):
    """User followers/subscriptions model."""
    __tablename__ = "followers"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    follower_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    followed_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class SellerRating(Base):
    """Ratings given to a seller by users."""
    __tablename__ = "seller_ratings"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    seller_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rater_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rating = Column(Float, nullable=False)
    feedback = Column(Text, nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # No unique constraint on (seller_id, rater_id) on purpose: a buyer may
    # rate the same seller after each completed order. init_db() drops the old
    # uq_seller_rater constraint if a previous deploy created it.

