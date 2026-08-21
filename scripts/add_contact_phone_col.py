import asyncio
import sys
import os

# scripts/ lives one level below the project root, which is where `app` is.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import settings
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text

async def main():
    print("Database URL:", settings.masked_database_url)
    engine = create_async_engine(settings.DATABASE_URL)
    async with engine.begin() as conn:
        await conn.execute(text("ALTER TABLE listings ADD COLUMN IF NOT EXISTS contact_phone VARCHAR(20)"))
        print("Column contact_phone added/verified successfully!")
    await engine.dispose()

if __name__ == "__main__":
    asyncio.run(main())
