import uuid

from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey, Integer,
    String, Text, UniqueConstraint, func, JSON,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.database import Base


class Listing(Base):
    """Product listing / e'lon model."""
    __tablename__ = "listings"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    category_id = Column(
        Integer,
        ForeignKey("categories.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    price = Column(Float, nullable=True)
    currency = Column(String(10), default="UZS")
    is_negotiable = Column(Boolean, default=False)
    condition = Column(String(20), default="used")  # new, used, excellent
    status = Column(
        String(20),
        default="pending",
        nullable=False,
        index=True,
    )  # draft, pending, active, sold, archived, rejected
    reject_reason = Column(String(500), nullable=True)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    region = Column(String(100), nullable=True)
    city = Column(String(100), nullable=True)
    country = Column(String(100), nullable=True)
    market = Column(String(100), nullable=True)
    shop_number = Column(String(50), nullable=True)
    contact_type = Column(String(20), default="both")  # chat, phone, both
    contact_phone = Column(String(20), nullable=True)
    video_url = Column(String(500), nullable=True)
    views_count = Column(Integer, default=0)
    favorites_count = Column(Integer, default=0)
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
    # TODO: unused — never written or read anywhere. Listings do not expire;
    # promotion expiry is handled by promoted_until at query time. Kept only
    # because dropping the column needs a migration.
    expires_at = Column(DateTime(timezone=True), nullable=True)
    promoted_until = Column(DateTime(timezone=True), nullable=True)
    attributes = Column(JSON, nullable=True)

    # Relationships
    user = relationship("User", back_populates="listings")
    category = relationship("Category", back_populates="listings")
    images = relationship(
        "ListingImage",
        back_populates="listing",
        cascade="all, delete-orphan",
        order_by="ListingImage.sort_order",
    )
    comments = relationship(
        "ListingComment",
        back_populates="listing",
        cascade="all, delete-orphan",
    )

    def __repr__(self):
        return f"<Listing {self.title[:30]}>"


class ListingImage(Base):
    """Images attached to a listing."""
    __tablename__ = "listing_images"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    listing_id = Column(
        UUID(as_uuid=True),
        ForeignKey("listings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    image_url = Column(String(500), nullable=False)
    thumbnail_url = Column(String(500), nullable=False)
    sort_order = Column(Integer, default=0)
    is_cover = Column(Boolean, default=False)

    # Relationships
    listing = relationship("Listing", back_populates="images")


class Favorite(Base):
    """User favorite listings."""
    __tablename__ = "favorites"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    listing_id = Column(
        UUID(as_uuid=True),
        ForeignKey("listings.id", ondelete="CASCADE"),
        nullable=False,
    )
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    __table_args__ = (
        # One favorite per user per listing. The previous value here was
        # {"sqlite_autoincrement": True}, which is a no-op on PostgreSQL and
        # left duplicates possible.
        UniqueConstraint("user_id", "listing_id", name="uq_favorite_user_listing"),
    )


class ListingComment(Base):
    """User comments on a listing."""
    __tablename__ = "listing_comments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    listing_id = Column(
        UUID(as_uuid=True),
        ForeignKey("listings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    content = Column(Text, nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    listing = relationship("Listing", back_populates="comments")
    user = relationship("User", lazy="selectin")

