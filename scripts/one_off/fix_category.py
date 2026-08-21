"""ONE-OFF: rename the mangled "Home & Garden" category row.

This used to run on every application startup from init_db(), which meant the
server rewrote category names on each boot. It is a data correction, not a
migration — run it by hand if the row is wrong, then leave it alone.

    python scripts/one_off/fix_category.py
"""

import asyncio
import os
import sys

# scripts/one_off/ is two levels below the project root.
sys.path.insert(
    0,
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
)

from sqlalchemy import text

from app.database import engine


async def main():
    async with engine.begin() as conn:
        res = await conn.execute(text("UPDATE categories SET name_uz = 'Uy va bog''', name_ru = 'Дом и сад', name_en = 'Home & Garden' WHERE id = 6 OR slug = 'home-garden' OR name_uz ILIKE '%voy%'"))
        print(f"Successfully updated category in PostgreSQL! Rows affected: {res.rowcount}")

if __name__ == "__main__":
    asyncio.run(main())
