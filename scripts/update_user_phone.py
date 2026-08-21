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
        # Get users with NULL phone
        res = await conn.execute(text("SELECT id, first_name, last_name, phone FROM users WHERE phone IS NULL"))
        users = res.all()
        print(f"Users with NULL phone: {len(users)}")
        
        for idx, u in enumerate(users):
            phone = f"+99890777{idx:04d}"
            await conn.execute(text("UPDATE users SET phone = :phone WHERE id = :uid"), {"phone": phone, "uid": u.id})
            print(f"Updated user {u.id} ({u.first_name}) -> phone: {phone}")

        check = await conn.execute(text("SELECT id, first_name, phone FROM users"))
        print("\n--- All Users in DB ---")
        for u in check.all():
            print("User in DB:", u)
            
    await engine.dispose()

if __name__ == "__main__":
    asyncio.run(main())
