import asyncio
from app.database import engine
from sqlalchemy import text

async def main():
    async with engine.begin() as conn:
        await conn.execute(text("ALTER TABLE listings ADD COLUMN IF NOT EXISTS video_url VARCHAR(500);"))
        print("Successfully added video_url column to listings table!")
        
        res = await conn.execute(text("SELECT column_name FROM information_schema.columns WHERE table_name = 'listings' AND column_name = 'video_url';"))
        row = res.fetchone()
        print(f"Verified video_url column exists in listings: {row is not None}")

if __name__ == "__main__":
    asyncio.run(main())
