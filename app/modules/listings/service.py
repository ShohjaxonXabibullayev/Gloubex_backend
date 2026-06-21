import logging
from typing import Optional
from uuid import UUID

from sqlalchemy import select, func, and_, or_, case
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.core.exceptions import (
    BadRequestException,
    NotFoundException,
    ForbiddenException,
)
from app.modules.listings.models import Listing, ListingImage, Favorite
from app.modules.listings.schemas import (
    ListingCreateRequest,
    ListingUpdateRequest,
)
from app.modules.auth.models import User

logger = logging.getLogger(__name__)


class ListingService:
    """Listing business logic."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_listing(
        self,
        user_id: UUID,
        data: ListingCreateRequest,
    ) -> Listing:
        """Create a new listing (status = pending for moderation)."""
        listing = Listing(
            user_id=user_id,
            category_id=data.category_id,
            title=data.title,
            description=data.description,
            price=data.price,
            currency=data.currency,
            is_negotiable=data.is_negotiable,
            condition=data.condition,
            latitude=data.latitude,
            longitude=data.longitude,
            region=data.region,
            city=data.city,
            contact_type=data.contact_type,
            status="active",  # Auto-approve for MVP; change to "pending" later
        )
        self.db.add(listing)
        await self.db.flush()
        await self.db.refresh(listing, ["images"])
        logger.info(f"Listing created: {listing.id} by user {user_id}")
        return listing

    async def get_listing(
        self,
        listing_id: UUID,
        viewer_id: Optional[UUID] = None,
    ) -> dict:
        """Get listing details with seller info and favorite status."""
        result = await self.db.execute(
            select(Listing)
            .options(selectinload(Listing.images))
            .where(Listing.id == listing_id)
        )
        listing = result.scalar_one_or_none()
        if not listing:
            raise NotFoundException("Listing not found")

        # Increment view count
        listing.views_count += 1
        await self.db.flush()

        # Get seller info
        seller_result = await self.db.execute(
            select(User).where(User.id == listing.user_id)
        )
        seller = seller_result.scalar_one_or_none()

        # Check if favorited
        is_favorited = False
        if viewer_id:
            fav_result = await self.db.execute(
                select(Favorite).where(
                    and_(
                        Favorite.user_id == viewer_id,
                        Favorite.listing_id == listing_id,
                    )
                )
            )
            is_favorited = fav_result.scalar_one_or_none() is not None

        return {
            "listing": listing,
            "seller": seller,
            "is_favorited": is_favorited,
        }

    async def list_listings(
        self,
        page: int = 1,
        page_size: int = 20,
        category_id: Optional[int] = None,
        min_price: Optional[float] = None,
        max_price: Optional[float] = None,
        condition: Optional[str] = None,
        region: Optional[str] = None,
        sort_by: str = "newest",
        search_query: Optional[str] = None,
        viewer_id: Optional[UUID] = None,
    ) -> dict:
        """List active listings with filters and pagination."""
        query = select(Listing).where(Listing.status == "active")

        # Filters
        if category_id:
            query = query.where(Listing.category_id == category_id)
        if min_price is not None:
            query = query.where(Listing.price >= min_price)
        if max_price is not None:
            query = query.where(Listing.price <= max_price)
        if condition:
            query = query.where(Listing.condition == condition)
        if region:
            query = query.where(Listing.region == region)
        if search_query:
            query = query.where(
                or_(
                    Listing.title.ilike(f"%{search_query}%"),
                    Listing.description.ilike(f"%{search_query}%"),
                )
            )

        # Count total
        count_query = select(func.count()).select_from(query.subquery())
        total_result = await self.db.execute(count_query)
        total = total_result.scalar()

        # Sorting
        if sort_by == "newest":
            query = query.order_by(Listing.created_at.desc())
        elif sort_by == "price_asc":
            query = query.order_by(Listing.price.asc().nulls_last())
        elif sort_by == "price_desc":
            query = query.order_by(Listing.price.desc().nulls_last())
        elif sort_by == "popular":
            query = query.order_by(Listing.views_count.desc())

        # Pagination
        offset = (page - 1) * page_size
        query = query.offset(offset).limit(page_size)
        query = query.options(selectinload(Listing.images))

        result = await self.db.execute(query)
        listings = result.scalars().all()

        return {
            "items": listings,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size,
        }

    async def update_listing(
        self,
        listing_id: UUID,
        user_id: UUID,
        data: ListingUpdateRequest,
    ) -> Listing:
        """Update a listing (only by owner)."""
        result = await self.db.execute(
            select(Listing)
            .options(selectinload(Listing.images))
            .where(Listing.id == listing_id)
        )
        listing = result.scalar_one_or_none()
        if not listing:
            raise NotFoundException("Listing not found")
        if listing.user_id != user_id:
            raise ForbiddenException("You can only edit your own listings")

        # Update fields
        update_data = data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(listing, field, value)

        await self.db.flush()
        await self.db.refresh(listing)
        return listing

    async def delete_listing(self, listing_id: UUID, user_id: UUID):
        """Delete/archive a listing (only by owner)."""
        result = await self.db.execute(
            select(Listing).where(Listing.id == listing_id)
        )
        listing = result.scalar_one_or_none()
        if not listing:
            raise NotFoundException("Listing not found")
        if listing.user_id != user_id:
            raise ForbiddenException("You can only delete your own listings")

        listing.status = "archived"
        await self.db.flush()

    async def mark_sold(self, listing_id: UUID, user_id: UUID):
        """Mark listing as sold."""
        result = await self.db.execute(
            select(Listing).where(Listing.id == listing_id)
        )
        listing = result.scalar_one_or_none()
        if not listing:
            raise NotFoundException("Listing not found")
        if listing.user_id != user_id:
            raise ForbiddenException("You can only modify your own listings")

        listing.status = "sold"
        await self.db.flush()

    async def toggle_favorite(
        self,
        listing_id: UUID,
        user_id: UUID,
    ) -> bool:
        """Toggle favorite status. Returns True if added, False if removed."""
        # Check if listing exists
        listing_result = await self.db.execute(
            select(Listing).where(Listing.id == listing_id)
        )
        listing = listing_result.scalar_one_or_none()
        if not listing:
            raise NotFoundException("Listing not found")

        # Check if already favorited
        fav_result = await self.db.execute(
            select(Favorite).where(
                and_(
                    Favorite.user_id == user_id,
                    Favorite.listing_id == listing_id,
                )
            )
        )
        existing = fav_result.scalar_one_or_none()

        if existing:
            # Remove favorite
            await self.db.delete(existing)
            listing.favorites_count = max(0, listing.favorites_count - 1)
            await self.db.flush()
            return False
        else:
            # Add favorite
            fav = Favorite(user_id=user_id, listing_id=listing_id)
            self.db.add(fav)
            listing.favorites_count += 1
            await self.db.flush()
            return True

    async def get_user_listings(
        self,
        user_id: UUID,
        status: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        """Get listings by user."""
        query = select(Listing).where(Listing.user_id == user_id)
        if status:
            query = query.where(Listing.status == status)

        count_query = select(func.count()).select_from(query.subquery())
        total_result = await self.db.execute(count_query)
        total = total_result.scalar()

        query = query.order_by(Listing.created_at.desc())
        offset = (page - 1) * page_size
        query = query.offset(offset).limit(page_size)
        query = query.options(selectinload(Listing.images))

        result = await self.db.execute(query)
        listings = result.scalars().all()

        return {
            "items": listings,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size,
        }

    async def get_favorites(
        self,
        user_id: UUID,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        """Get user's favorite listings."""
        query = (
            select(Listing)
            .join(Favorite, Favorite.listing_id == Listing.id)
            .where(Favorite.user_id == user_id)
            .where(Listing.status == "active")
        )

        count_query = select(func.count()).select_from(query.subquery())
        total_result = await self.db.execute(count_query)
        total = total_result.scalar()

        query = query.order_by(Favorite.created_at.desc())
        offset = (page - 1) * page_size
        query = query.offset(offset).limit(page_size)
        query = query.options(selectinload(Listing.images))

        result = await self.db.execute(query)
        listings = result.scalars().all()

        return {
            "items": listings,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size,
        }
