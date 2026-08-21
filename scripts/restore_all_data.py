import asyncio
import logging
import os
import sys
import uuid
from datetime import datetime, timezone

# scripts/ lives one level below the project root, which is where `app` is.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select, text
from app.database import async_session
from app.modules.auth.models import User
from app.modules.categories.models import Category
from app.modules.categories.seed import seed_categories
from app.modules.listings.models import Listing, ListingImage
from app.core.search import search_service
from app.core.security import hash_password

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DEMO_LISTINGS = [
    {
        "title": "Chevrolet Cobalt 2023 Avtomat",
        "description": "Ideal holatda, 15,000 km yurgan, xarajatisiz. Birinchi qo'l haydalgan.",
        "price": 125000000.0,
        "currency": "UZS",
        "condition": "used",
        "region": "Toshkent shahri",
        "city": "Yunusobod t-ni",
        "country": "🇺🇿 O'zbekiston",
        "market": "Abu Sahiy",
        "shop_number": "A-12",
        "images": [
            "https://images.unsplash.com/photo-1549399542-7e3f8b79c341?w=800",
            "https://images.unsplash.com/photo-1503376780353-7e6692767b70?w=800"
        ]
    },
    {
        "title": "iPhone 15 Pro Max 256GB Natural Titanium",
        "description": "Yangi, yangi yopiq qutida. Kafolati bor 1 yil.",
        "price": 14200000.0,
        "currency": "UZS",
        "condition": "new",
        "region": "Toshkent shahri",
        "city": "Chilonzor t-ni",
        "country": "🇺🇿 O'zbekiston",
        "market": "Malika",
        "shop_number": "B-45",
        "images": [
            "https://images.unsplash.com/photo-1695048133142-1a20484d2569?w=800",
            "https://images.unsplash.com/photo-1511707171634-5f897ff02aa9?w=800"
        ]
    },
    {
        "title": "Samsung Galaxy S24 Ultra 512GB",
        "description": "Zo'r holatda, chizilgan joyi yo'q, karobka-dokument bor.",
        "price": 11800000.0,
        "currency": "UZS",
        "condition": "used",
        "region": "Samarqand viloyati",
        "city": "Samarqand sh.",
        "country": "🇺🇿 O'zbekiston",
        "market": "Metro",
        "shop_number": "12",
        "images": [
            "https://images.unsplash.com/photo-1610945265064-0e34e5519bbf?w=800"
        ]
    },
    {
        "title": "2-xona xonadon Chilonzor 9-kvartal",
        "description": "Yevro remont, jihozlari bilan birga sotiladi. 4-qavat, 5 qavatli uy.",
        "price": 58000.0,
        "currency": "USD",
        "condition": "used",
        "region": "Toshkent shahri",
        "city": "Chilonzor t-ni",
        "country": "🇺🇿 O'zbekiston",
        "market": "Keles",
        "shop_number": "Uy #44",
        "images": [
            "https://images.unsplash.com/photo-1502672260266-1c1ef2d93688?w=800",
            "https://images.unsplash.com/photo-1560448204-e02f11c3d0e2?w=800"
        ]
    },
    {
        "title": "MacBook Pro 16 M2 Max 32GB 1TB",
        "description": "Batareya cycle count 45. Ideall holatda, karobka bor.",
        "price": 2400.0,
        "currency": "USD",
        "condition": "used",
        "region": "Toshkent shahri",
        "city": "Mirzo Ulug'bek t-ni",
        "country": "🇺🇿 O'zbekiston",
        "market": "Malika",
        "shop_number": "A-01",
        "images": [
            "https://images.unsplash.com/photo-1517336714731-489689fd1ca8?w=800"
        ]
    }
]

async def restore_all():
    print("🚀 Barcha ma'lumotlarni qayta tiklash boshlandi...")

    async with async_session() as session:
        # Step 0: Ensure missing columns exist in database
        logger.info("Step 0: Ensuring database columns exist...")
        alter_statements = [
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS country VARCHAR(100);",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS market VARCHAR(100);",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS shop_number VARCHAR(50);",
            "ALTER TABLE listings ADD COLUMN IF NOT EXISTS country VARCHAR(100);",
            "ALTER TABLE listings ADD COLUMN IF NOT EXISTS market VARCHAR(100);",
            "ALTER TABLE listings ADD COLUMN IF NOT EXISTS shop_number VARCHAR(50);",
            "ALTER TABLE listings ADD COLUMN IF NOT EXISTS video_url VARCHAR(500);",
            "ALTER TABLE listings ADD COLUMN IF NOT EXISTS promoted_until TIMESTAMP WITH TIME ZONE;",
        ]
        for stmt in alter_statements:
            try:
                await session.execute(text(stmt))
            except Exception as e:
                logger.warning(f"Alter table warning: {e}")
        await session.commit()

        # 1. Truncate Categories & Reseed
        logger.info("Step 1: Truncating categories and reseeding...")
        await session.execute(text("TRUNCATE TABLE categories CASCADE;"))
        await session.commit()
    
    await seed_categories()
    print("✅ 1. Kategoriyalar to'liq tiklandi!")

    async with async_session() as session:
        # 2. Get or create demo user
        result = await session.execute(select(User).limit(1))
        user = result.scalar_one_or_none()
        if not user:
            user = User(
                phone_number="+998901234567",
                hashed_password=hash_password("password123"),
                full_name="Rasmiy Sotuvchi",
                role="seller",
                is_active=True,
                is_verified=True
            )
            session.add(user)
            await session.flush()
            await session.commit()

        # 3. Check listings
        result = await session.execute(select(Listing).limit(1))
        has_listings = result.scalar_one_or_none() is not None

        if not has_listings:
            logger.info("Step 2: Database listings empty. Seeding demo listings...")
            # Get a category id
            cat_res = await session.execute(select(Category).where(Category.parent_id.isnot(None)).limit(1))
            cat = cat_res.scalar_one_or_none()
            cat_id = cat.id if cat else None

            for item in DEMO_LISTINGS:
                imgs = item.pop("images", [])
                listing = Listing(
                    id=uuid.uuid4(),
                    user_id=user.id,
                    category_id=cat_id,
                    status="active",
                    created_at=datetime.now(timezone.utc),
                    **item
                )
                session.add(listing)
                await session.flush()

                for idx, img_url in enumerate(imgs):
                    limg = ListingImage(
                        id=uuid.uuid4(),
                        listing_id=listing.id,
                        image_url=img_url,
                        thumbnail_url=img_url,
                        sort_order=idx
                    )
                    session.add(limg)
            await session.commit()
            print("✅ 2. Namuna e'lonlar tiklandi va bazaga yozildi!")
        else:
            print("ℹ️ 2. Bazada e'lonlar mavjud.")

        # 4. Reindex active listings to Meilisearch
        result = await session.execute(select(Listing).where(Listing.status == "active"))
        active_listings = result.scalars().all()
        indexed = 0
        for l in active_listings:
            try:
                await search_service.index_listing(l)
                indexed += 1
            except Exception as e:
                logger.warning(f"Meilisearch indexing warning for {l.id}: {e}")

        print(f"✅ 3. {indexed} ta aktiv e'lon Meilisearch qidiruviga sinxronizatsiya qilindi!")

    print("\n🎉 Barcha ma'lumotlar (Kategoriyalar, E'lonlar va Qidiruv indeksi) muvaffaqiyatli tiklandi!")

if __name__ == "__main__":
    asyncio.run(restore_all())
