import asyncio
import sys
from app.database import engine
from sqlalchemy import text

async def main():
    async with engine.begin() as conn:
        res = await conn.execute(text("UPDATE categories SET name_uz = 'Uy va bog''', name_ru = 'Дом и сад', name_en = 'Home & Garden' WHERE id = 6 OR slug = 'home-garden' OR name_uz ILIKE '%voy%'"))
        print(f"Successfully updated category in PostgreSQL! Rows affected: {res.rowcount}")

if __name__ == "__main__":
    asyncio.run(main())
