import asyncio
import os
import sys

# scripts/ lives one level below the project root, which is where `app` is.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import settings
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text

async def main():
    print("Settings DATABASE_URL:", settings.masked_database_url)
    engine = create_async_engine(settings.DATABASE_URL)
    async with engine.connect() as conn:
        result = await conn.execute(text("SELECT id, title, price, status FROM listings"))
        rows = result.all()
        print(f"Total listings in DB: {len(rows)}")
        for r in rows:
            print(r)
            
        # Get images
        img_result = await conn.execute(text("SELECT id, listing_id, image_url, thumbnail_url FROM listing_images"))
        imgs = img_result.all()
        print(f"\nTotal images in DB: {len(imgs)}")
        for img in imgs:
            print(img)
            
    await engine.dispose()

asyncio.run(main())
