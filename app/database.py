from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from app.config import settings


engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
    pool_size=20,
    max_overflow=10,
    pool_pre_ping=True,
    pool_recycle=3600,
)

async_session = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""
    pass


async def get_db() -> AsyncSession:
    """Dependency for getting async database session."""
    async with async_session() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


import logging

from sqlalchemy import text

logger = logging.getLogger(__name__)

# Idempotent schema fix-ups applied on every startup. Each entry runs in its
# own transaction so one failure cannot roll back the others.
#
# Only put statements here that are safe to re-run forever. One-off data
# corrections belong in scripts/, not in the startup path — see
# scripts/README.md.
_MIGRATION_STATEMENTS = [
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS country VARCHAR(100);",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS market VARCHAR(100);",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS shop_number VARCHAR(50);",
    "ALTER TABLE listings ADD COLUMN IF NOT EXISTS country VARCHAR(100);",
    "ALTER TABLE listings ADD COLUMN IF NOT EXISTS market VARCHAR(100);",
    "ALTER TABLE listings ADD COLUMN IF NOT EXISTS shop_number VARCHAR(50);",
    "ALTER TABLE listings ADD COLUMN IF NOT EXISTS contact_phone VARCHAR(20);",
    "ALTER TABLE listings ADD COLUMN IF NOT EXISTS video_url VARCHAR(500);",
    "ALTER TABLE listings ADD COLUMN IF NOT EXISTS promoted_until TIMESTAMP WITH TIME ZONE;",
    # A buyer may rate the same seller once per completed order.
    "ALTER TABLE seller_ratings DROP CONSTRAINT IF EXISTS uq_seller_rater;",
    # --- favorites: enforce one row per (user, listing) -------------------
    # create_all() only adds the constraint to brand-new tables, so an
    # existing deployment needs the duplicates cleared first. Keep the oldest
    # row of each group, then add the constraint, then fix the denormalised
    # counter. All three are no-ops once they have run.
    """
    DELETE FROM favorites f
    USING favorites keep
    WHERE f.user_id = keep.user_id
      AND f.listing_id = keep.listing_id
      AND (keep.created_at, keep.id) < (f.created_at, f.id);
    """,
    """
    ALTER TABLE favorites
    ADD CONSTRAINT uq_favorite_user_listing UNIQUE (user_id, listing_id);
    """,
    """
    UPDATE listings l
    SET favorites_count = c.cnt
    FROM (
        SELECT listing_id, COUNT(*) AS cnt FROM favorites GROUP BY listing_id
    ) c
    WHERE c.listing_id = l.id AND l.favorites_count <> c.cnt;
    """,
    """
    UPDATE listings SET favorites_count = 0
    WHERE favorites_count <> 0
      AND id NOT IN (SELECT listing_id FROM favorites);
    """,
]


async def init_db():
    """Create all tables and apply idempotent schema fix-ups."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    for stmt in _MIGRATION_STATEMENTS:
        try:
            async with engine.begin() as conn:
                await conn.execute(text(stmt))
        except Exception as e:
            # "already exists" on the ADD CONSTRAINT is the normal steady
            # state; anything else is worth seeing in the logs.
            logger.warning(
                "init_db: statement failed (%s): %s",
                " ".join(stmt.split())[:80],
                e,
            )


# Import all models to ensure they are registered in the SQLAlchemy metadata and mapper registry
from app.modules.auth.models import User, Device, OTPCode, Follower, SellerRating
from app.modules.categories.models import Category
from app.modules.listings.models import Listing, ListingImage, Favorite, ListingComment
from app.modules.orders.models import Order, Transaction, Escrow, SellerWallet, Withdrawal, WalletTransaction
from app.modules.chat.models import Conversation, Message, Report
from app.modules.notifications.models import Notification
