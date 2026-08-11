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


from sqlalchemy import text

async def init_db():
    """Create all tables and auto-verify missing columns."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        
        alter_statements = [
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS country VARCHAR(100);",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS market VARCHAR(100);",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS shop_number VARCHAR(50);",
            "ALTER TABLE listings ADD COLUMN IF NOT EXISTS country VARCHAR(100);",
            "ALTER TABLE listings ADD COLUMN IF NOT EXISTS market VARCHAR(100);",
            "ALTER TABLE listings ADD COLUMN IF NOT EXISTS shop_number VARCHAR(50);",
            "ALTER TABLE listings ADD COLUMN IF NOT EXISTS contact_phone VARCHAR(20);",
            "ALTER TABLE listings ADD COLUMN IF NOT EXISTS video_url VARCHAR(500);",
            "ALTER TABLE listings ADD COLUMN IF NOT EXISTS promoted_until TIMESTAMP WITH TIME ZONE;",
            "ALTER TABLE seller_ratings DROP CONSTRAINT IF EXISTS uq_seller_rater;",
            "UPDATE categories SET name_uz = 'Uy va bog''', name_ru = 'Дом и сад', name_en = 'Home & Garden' WHERE id = 6 OR id = 1041 OR slug = 'home-garden' OR name_uz ILIKE '%voy%' OR name_uz ILIKE '%bot%';",
        ]
        for stmt in alter_statements:
            try:
                await conn.execute(text(stmt))
            except Exception:
                pass


# Import all models to ensure they are registered in the SQLAlchemy metadata and mapper registry
from app.modules.auth.models import User, Device, OTPCode, Follower, SellerRating
from app.modules.categories.models import Category
from app.modules.listings.models import Listing, ListingImage, Favorite, ListingComment
from app.modules.orders.models import Order, Transaction, Escrow, SellerWallet, Withdrawal, WalletTransaction
from app.modules.chat.models import Conversation, Message, Report
from app.modules.notifications.models import Notification
