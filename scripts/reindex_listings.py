"""Re-index every active listing into Meilisearch.

Run after restoring a database dump, changing the index schema, or whenever
search results look stale. Safe to re-run: add_documents upserts by id.

Usage:
    python scripts/reindex_listings.py
"""

import asyncio
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select

from app.core.search import search_service
from app.database import async_session
from app.modules.listings.models import Listing

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BATCH_SIZE = 500


async def reindex_all_listings() -> int:
    if not search_service.is_available:
        print("❌ Meilisearch is not reachable. Check MEILISEARCH_URL / MEILISEARCH_API_KEY.")
        return 1

    indexed = 0
    seen = 0
    async with async_session() as session:
        result = await session.stream_scalars(
            select(Listing).where(Listing.status == "active")
        )
        batch = []
        async for listing in result:
            batch.append(listing)
            seen += 1
            if len(batch) >= BATCH_SIZE:
                indexed += await search_service.index_listings_bulk(batch)
                batch = []
        if batch:
            indexed += await search_service.index_listings_bulk(batch)

    print(f"✅ Re-indexed {indexed}/{seen} active listings to Meilisearch.")
    return 0 if indexed == seen else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(reindex_all_listings()))
