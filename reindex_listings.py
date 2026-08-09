import asyncio
import logging
from sqlalchemy import select
from app.database import async_session
from app.modules.listings.models import Listing
from app.core.search import search_service

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def reindex_all_listings():
    async with async_session() as session:
        result = await session.execute(select(Listing))
        all_listings = result.scalars().all()
        logger.info(f"Found {len(all_listings)} total listings in database.")

        active_listings = [l for l in all_listings if l.status == "active"]
        logger.info(f"Indexing {len(active_listings)} active listings to Meilisearch...")

        success_count = 0
        for listing in active_listings:
            try:
                await search_service.index_listing(listing)
                success_count += 1
            except Exception as e:
                logger.warning(f"Failed to index listing {listing.id}: {e}")

        print(f"✅ Successfully re-indexed {success_count}/{len(active_listings)} active listings to Meilisearch!")

if __name__ == "__main__":
    asyncio.run(reindex_all_listings())
