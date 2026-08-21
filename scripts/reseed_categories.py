import asyncio
import os
import sys

# scripts/ lives one level below the project root, which is where `app` is.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from app.database import async_session
from app.modules.categories.seed import seed_categories

async def main():
    async with async_session() as session:
        print("Cleaning up old categories...")
        # Truncate categories table with CASCADE to clear foreign key dependencies
        await session.execute(text("TRUNCATE TABLE categories CASCADE;"))
        await session.commit()
        print("Categories table truncated.")
    
    print("Seeding new categories...")
    await seed_categories()
    print("Reseed completed successfully!")

if __name__ == "__main__":
    asyncio.run(main())
