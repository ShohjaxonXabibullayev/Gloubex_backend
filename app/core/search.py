import asyncio
import logging
from typing import List, Optional
from uuid import UUID
import meilisearch
from app.config import settings
from app.modules.listings.models import Listing

logger = logging.getLogger(__name__)


class MeiliSearchService:
    """Service to handle Meilisearch full-text search indexing and querying."""

    def __init__(self):
        self.client = None
        self.index = None
        self.is_available = False
        
        if settings.MEILISEARCH_URL:
            try:
                # Use default key "gloubex-search-key" if key is empty/not set
                api_key = settings.MEILISEARCH_API_KEY or "gloubex-search-key"
                self.client = meilisearch.Client(settings.MEILISEARCH_URL, api_key)
                
                # Check connection and initialize index
                self.index = self.client.index("listings")
                
                # Set search configurations in a background thread
                self._configure_index()
                self.is_available = True
                logger.info("Meilisearch client initialized and configured successfully.")
            except Exception as e:
                logger.warning(f"Meilisearch connection failed: {e}. Search will fallback to DB.")

    def _configure_index(self):
        """Setup index settings for listings."""
        try:
            self.index.update_searchable_attributes(["title", "description", "region", "city"])
            self.index.update_filterable_attributes(["category_id", "condition", "region", "status", "price", "currency"])
            self.index.update_sortable_attributes(["price", "created_at"])
        except Exception as e:
            logger.error(f"Failed to configure Meilisearch index settings: {e}")

    @staticmethod
    def _to_document(listing: Listing) -> dict:
        """Format a listing as a Meilisearch document."""
        return {
            "id": str(listing.id),
            "title": listing.title,
            "description": listing.description,
            "price": float(listing.price) if listing.price is not None else 0.0,
            "currency": listing.currency,
            "condition": listing.condition,
            "category_id": listing.category_id,
            "region": listing.region,
            "city": listing.city,
            "status": listing.status,
            "created_at": int(listing.created_at.timestamp()) if listing.created_at else 0,
        }

    async def index_listing(self, listing: Listing):
        """Add or update a listing document in Meilisearch."""
        if not self.is_available or not self.index:
            return

        doc = self._to_document(listing)

        try:
            await asyncio.to_thread(self.index.add_documents, [doc])
            logger.info(f"Listing {listing.id} indexed in Meilisearch.")
        except Exception as e:
            logger.error(f"Failed to index listing {listing.id} in Meilisearch: {e}")

    async def index_listings_bulk(self, listings: List[Listing]) -> int:
        """Index many listings in a single request.

        `index_listing` costs one HTTP round trip per listing, which makes a
        full resync O(n) requests. Returns the number of documents sent.
        """
        if not self.is_available or not self.index or not listings:
            return 0

        docs = [self._to_document(listing) for listing in listings]

        try:
            await asyncio.to_thread(self.index.add_documents, docs)
            logger.info(f"Indexed {len(docs)} listings in Meilisearch.")
            return len(docs)
        except Exception as e:
            logger.error(f"Failed to bulk-index {len(docs)} listings in Meilisearch: {e}")
            return 0

    async def remove_listing(self, listing_id: UUID):
        """Remove a listing from Meilisearch index."""
        if not self.is_available or not self.index:
            return
            
        try:
            await asyncio.to_thread(self.index.delete_document, str(listing_id))
            logger.info(f"Listing {listing_id} deleted from Meilisearch.")
        except Exception as e:
            logger.error(f"Failed to delete listing {listing_id} from Meilisearch: {e}")

    async def search_listings(
        self,
        q: str,
        category_id: Optional[int] = None,
        condition: Optional[str] = None,
        region: Optional[str] = None,
        min_price: Optional[float] = None,
        max_price: Optional[float] = None,
        currency: Optional[str] = None,
        sort_by: str = "newest",
        page: int = 1,
        page_size: int = 20,
    ) -> Optional[tuple[int, List[UUID]]]:
        """Search listings in Meilisearch.
        
        Returns a tuple of (total_hits, list_of_matching_uuids), or None if Meilisearch is not available.
        """
        if not self.is_available or not self.index:
            return None
            
        # Build filter query compatible with Meilisearch syntax
        filter_parts = ["status = active"]
        if category_id:
            filter_parts.append(f"category_id = {category_id}")
        if condition:
            filter_parts.append(f"condition = '{condition}'")
        if region:
            filter_parts.append(f"region = '{region}'")
        if min_price is not None:
            filter_parts.append(f"price >= {min_price}")
        if max_price is not None:
            filter_parts.append(f"price <= {max_price}")
        if currency:
            filter_parts.append(f"currency = '{currency}'")
            
        filter_str = " AND ".join(filter_parts)
        
        # Build sort parameter
        sort_query = []
        if sort_by == "newest":
            sort_query.append("created_at:desc")
        elif sort_by == "price_asc":
            sort_query.append("price:asc")
        elif sort_by == "price_desc":
            sort_query.append("price:desc")
            
        offset = (page - 1) * page_size
        
        try:
            params = {
                "filter": filter_str if filter_str else None,
                "sort": sort_query if sort_query else None,
                "limit": page_size,
                "offset": offset,
            }
            # Clean None values
            params = {k: v for k, v in params.items() if v is not None}
            
            search_res = await asyncio.to_thread(self.index.search, q, params)
            hits = search_res.get("hits", [])
            
            # Determine total hits
            total = search_res.get("estimatedTotalHits", len(hits))
            if "nbHits" in search_res:
                total = search_res["nbHits"]
            
            return total, [UUID(h["id"]) for h in hits]
        except Exception as e:
            logger.error(f"Meilisearch search failed: {e}")
            return None


# Global service instance
search_service = MeiliSearchService()
