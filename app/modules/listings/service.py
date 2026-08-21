import logging
from datetime import datetime, timezone, timedelta
from typing import Optional
from uuid import UUID

from sqlalchemy import select, func, and_, or_, case
from sqlalchemy.exc import IntegrityError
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
        promoted_until = None
        if getattr(data, "promoted_plan_id", None):
            days_map = {"3_days": 3, "7_days": 7, "15_days": 15, "30_days": 30}
            d = days_map.get(data.promoted_plan_id, 3)
            promoted_until = datetime.now(timezone.utc) + timedelta(days=d)

        listing = Listing(
            user_id=user_id,
            category_id=data.category_id or 7,
            title=data.title,
            description=data.description or data.title,
            price=data.price,
            currency=data.currency or "UZS",
            is_negotiable=data.is_negotiable,
            condition=data.condition or "used",
            latitude=data.latitude,
            longitude=data.longitude,
            region=data.region,
            city=data.city,
            country=data.country,
            market=data.market,
            shop_number=data.shop_number,
            contact_type=data.contact_type or "both",
            contact_phone=data.contact_phone,
            video_url=data.video_url,
            attributes=data.attributes,
            promoted_until=promoted_until,
            status="active",  # Auto-approve for MVP; change to "pending" later
        )
        self.db.add(listing)
        await self.db.flush()

        if data.image_urls:
            from app.modules.listings.models import ListingImage
            import uuid
            for idx, img_url in enumerate(data.image_urls):
                limg = ListingImage(
                    id=uuid.uuid4(),
                    listing_id=listing.id,
                    image_url=img_url,
                    thumbnail_url=img_url,
                    sort_order=idx
                )
                self.db.add(limg)
            await self.db.flush()

        res = await self.db.execute(
            select(Listing).options(selectinload(Listing.images)).where(Listing.id == listing.id)
        )
        listing = res.scalar_one()
        logger.info(f"Listing created: {listing.id} by user {user_id}")

        # Index in search
        try:
            from app.core.search import search_service
            await search_service.index_listing(listing)
        except Exception as e:
            logger.warning(f"Failed to index listing on creation: {e}")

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
        await self.db.refresh(listing, ["created_at", "updated_at"])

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
        market: Optional[str] = None,
        currency: Optional[str] = None,
        is_promoted: Optional[bool] = None,
        sort_by: str = "newest",
        search_query: Optional[str] = None,
        viewer_id: Optional[UUID] = None,
    ) -> dict:
        """List active listings with filters and pagination."""
        listings = []
        total = 0

        # 1. Try Meilisearch full-text search first if a query is provided
        if search_query:
            try:
                from app.core.search import search_service
                search_result = await search_service.search_listings(
                    q=search_query,
                    category_id=category_id,
                    condition=condition,
                    region=region,
                    min_price=min_price,
                    max_price=max_price,
                    currency=currency,
                    sort_by=sort_by,
                    page=page,
                    page_size=page_size,
                )
                if search_result is not None:
                    total, matched_ids = search_result
                    if matched_ids:
                        # Fetch database entities preserving Meilisearch sort order
                        order_by_clause = case(
                            {val: i for i, val in enumerate(matched_ids)},
                            value=Listing.id
                        )
                        query = (
                            select(Listing)
                            .options(selectinload(Listing.images))
                            .where(Listing.id.in_(matched_ids))
                            .order_by(order_by_clause)
                        )
                        if currency:
                            curr_upper = currency.upper().strip()
                            if curr_upper in ["USD", "$"]:
                                query = query.where(Listing.currency.in_(["USD", "$"]))
                            elif curr_upper in ["UZS", "SO'M", "SOM"]:
                                query = query.where(Listing.currency.in_(["UZS", "SO'M", "SOM"]))
                            elif curr_upper in ["EUR", "€"]:
                                query = query.where(Listing.currency.in_(["EUR", "€"]))
                            elif curr_upper in ["RUB", "₽"]:
                                query = query.where(Listing.currency.in_(["RUB", "₽"]))
                            else:
                                query = query.where(Listing.currency.ilike(curr_upper))
                        if is_promoted is True:
                            query = query.where(and_(Listing.promoted_until.isnot(None), Listing.promoted_until > func.now()))
                        result = await self.db.execute(query)
                        listings = result.scalars().all()
            except Exception as e:
                logger.error(f"Search fallback triggered due to error: {e}")

        # 2. Database Fallback (when no search query or Meilisearch is down)
        if not search_query or not listings:
            query = select(Listing).where(Listing.status == "active")

            # Filters
            if category_id:
                # Get category and all its children IDs recursively
                from app.modules.categories.models import Category
                cat_result = await self.db.execute(select(Category.id, Category.parent_id))
                cats = cat_result.all()
                
                descendants = [category_id]
                to_check = [category_id]
                while to_check:
                    current = to_check.pop(0)
                    children = [c_id for c_id, p_id in cats if p_id == current]
                    descendants.extend(children)
                    to_check.extend(children)
                
                query = query.where(Listing.category_id.in_(descendants))
            if min_price is not None:
                query = query.where(Listing.price >= min_price)
            if max_price is not None:
                query = query.where(Listing.price <= max_price)
            if condition:
                query = query.where(Listing.condition == condition)
            if is_promoted is True:
                query = query.where(and_(Listing.promoted_until.isnot(None), Listing.promoted_until > func.now()))
            if currency:
                curr_upper = currency.upper().strip()
                if curr_upper in ["USD", "$"]:
                    query = query.where(Listing.currency.in_(["USD", "$"]))
                elif curr_upper in ["UZS", "SO'M", "SOM"]:
                    query = query.where(Listing.currency.in_(["UZS", "SO'M", "SOM"]))
                elif curr_upper in ["EUR", "€"]:
                    query = query.where(Listing.currency.in_(["EUR", "€"]))
                elif curr_upper in ["RUB", "₽"]:
                    query = query.where(Listing.currency.in_(["RUB", "₽"]))
                else:
                    query = query.where(Listing.currency.ilike(curr_upper))
            if region:
                clean_region = region.replace(" sh.", "").replace(" vil.", "").strip()
                query = query.where(
                    or_(
                        Listing.region.ilike(f"%{clean_region}%"),
                        Listing.city.ilike(f"%{clean_region}%"),
                        Listing.location.ilike(f"%{clean_region}%")
                    )
                )
            if market:
                query = query.where(Listing.market.ilike(f"%{market}%"))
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

            # Sorting (Active target/promoted listings are always pinned first)
            promoted_order = case(
                (and_(Listing.promoted_until.isnot(None), Listing.promoted_until > func.now()), 1),
                else_=0
            )

            if sort_by == "newest":
                query = query.order_by(promoted_order.desc(), Listing.created_at.desc())
            elif sort_by == "price_asc":
                query = query.order_by(promoted_order.desc(), Listing.price.asc().nulls_last())
            elif sort_by == "price_desc":
                query = query.order_by(promoted_order.desc(), Listing.price.desc().nulls_last())
            elif sort_by == "popular":
                query = query.order_by(promoted_order.desc(), Listing.views_count.desc())

            # Pagination
            offset = (page - 1) * page_size
            query = query.offset(offset).limit(page_size)
            query = query.options(selectinload(Listing.images))

            result = await self.db.execute(query)
            listings = result.scalars().all()

        # Check favorites for the listings if viewer_id is set
        favorited_ids = set()
        if viewer_id and listings:
            listing_ids = [l.id for l in listings]
            fav_result = await self.db.execute(
                select(Favorite.listing_id).where(
                    and_(
                        Favorite.user_id == viewer_id,
                        Favorite.listing_id.in_(listing_ids)
                    )
                )
            )
            favorited_ids = {str(r) for r in fav_result.scalars().all()}

        serialized_items = []
        for l in listings:
            item_dict = {
                "id": str(l.id),
                "user_id": str(l.user_id),
                "category_id": l.category_id,
                "title": l.title,
                "description": l.description,
                "price": l.price,
                "currency": l.currency,
                "is_negotiable": l.is_negotiable,
                "condition": l.condition,
                "status": l.status,
                "reject_reason": l.reject_reason,
                "latitude": l.latitude,
                "longitude": l.longitude,
                "region": l.region,
                "city": l.city,
                "country": getattr(l, "country", None),
                "market": getattr(l, "market", None),
                "shop_number": getattr(l, "shop_number", None),
                "contact_type": l.contact_type,
                "video_url": l.video_url,
                "views_count": l.views_count,
                "favorites_count": l.favorites_count,
                "created_at": l.created_at.isoformat() if l.created_at else None,
                "promoted_until": l.promoted_until.isoformat() if l.promoted_until else None,
                "is_promoted": bool(l.promoted_until and (l.promoted_until.replace(tzinfo=timezone.utc) if l.promoted_until.tzinfo is None else l.promoted_until) > datetime.now(timezone.utc)),
                "is_top": bool(l.promoted_until and (l.promoted_until.replace(tzinfo=timezone.utc) if l.promoted_until.tzinfo is None else l.promoted_until) > datetime.now(timezone.utc)),
                "attributes": l.attributes,
                "images": [
                    {
                        "id": str(img.id),
                        "image_url": img.image_url,
                        "thumbnail_url": img.thumbnail_url,
                        "sort_order": img.sort_order,
                        "is_cover": img.is_cover,
                    }
                    for img in l.images
                ],
                "is_favorited": str(l.id) in favorited_ids
            }
            serialized_items.append(item_dict)

        return {
            "items": serialized_items,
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
        image_urls = update_data.pop("image_urls", None)
        for field, value in update_data.items():
            setattr(listing, field, value)

        if image_urls is not None:
            from sqlalchemy import delete
            from app.modules.listings.models import ListingImage
            await self.db.execute(delete(ListingImage).where(ListingImage.listing_id == listing_id))
            for i, img_url in enumerate(image_urls):
                img = ListingImage(
                    listing_id=listing.id,
                    image_url=img_url,
                    thumbnail_url=img_url,
                    sort_order=i,
                    is_cover=(i == 0),
                )
                self.db.add(img)

        await self.db.flush()
        await self.db.refresh(listing)

        # Index in search
        try:
            from app.core.search import search_service
            await search_service.index_listing(listing)
        except Exception as e:
            logger.warning(f"Failed to index listing on update: {e}")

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

        # Remove from search
        try:
            from app.core.search import search_service
            await search_service.remove_listing(listing_id)
        except Exception as e:
            logger.warning(f"Failed to remove listing from search: {e}")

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

        # Remove from search
        try:
            from app.core.search import search_service
            await search_service.remove_listing(listing_id)
        except Exception as e:
            logger.warning(f"Failed to remove listing from search: {e}")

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

        # Check if already favorited. Use .first() rather than
        # .scalar_one_or_none(): before uq_favorite_user_listing existed
        # duplicate rows were possible, and a legacy duplicate must unfavorite
        # rather than raise MultipleResultsFound.
        fav_result = await self.db.execute(
            select(Favorite).where(
                and_(
                    Favorite.user_id == user_id,
                    Favorite.listing_id == listing_id,
                )
            )
        )
        existing = fav_result.scalars().first()

        if existing:
            # Remove favorite
            await self.db.delete(existing)
            listing.favorites_count = max(0, listing.favorites_count - 1)
            await self.db.flush()
            return False

        # Add favorite. Two concurrent taps race on the unique constraint;
        # the loser treats it as "already favorited" instead of erroring.
        fav = Favorite(user_id=user_id, listing_id=listing_id)
        self.db.add(fav)
        listing.favorites_count += 1
        try:
            await self.db.flush()
        except IntegrityError:
            await self.db.rollback()
            return True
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

        serialized_items = []
        for l in listings:
            item_dict = {
                "id": str(l.id),
                "user_id": str(l.user_id),
                "category_id": l.category_id,
                "title": l.title,
                "description": l.description,
                "price": l.price,
                "currency": l.currency,
                "is_negotiable": l.is_negotiable,
                "condition": l.condition,
                "status": l.status,
                "reject_reason": l.reject_reason,
                "latitude": l.latitude,
                "longitude": l.longitude,
                "region": l.region,
                "city": l.city,
                "contact_type": l.contact_type,
                "views_count": l.views_count,
                "favorites_count": l.favorites_count,
                "created_at": l.created_at.isoformat() if l.created_at else None,
                "updated_at": l.updated_at.isoformat() if l.updated_at else None,
                "images": [
                    {
                        "id": str(img.id),
                        "image_url": img.image_url,
                        "thumbnail_url": img.thumbnail_url,
                        "sort_order": img.sort_order,
                        "is_cover": img.is_cover,
                    }
                    for img in l.images
                ],
                "is_favorited": True
            }
            serialized_items.append(item_dict)

        return {
            "items": serialized_items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size,
        }

    async def upload_image(
        self,
        listing_id: UUID,
        user_id: UUID,
        file_bytes: bytes,
        filename: str,
    ) -> ListingImage:
        """Compress and upload a listing image."""
        # Check listing exists and belongs to user
        result = await self.db.execute(
            select(Listing)
            .options(selectinload(Listing.images))
            .where(Listing.id == listing_id)
        )
        listing = result.scalar_one_or_none()
        if not listing:
            raise NotFoundException("Listing not found")
        if listing.user_id != user_id:
            raise ForbiddenException("You can only upload images to your own listings")

        # Limit images
        if len(listing.images) >= settings.MAX_IMAGES_PER_LISTING:
            raise BadRequestException(f"You can only upload up to {settings.MAX_IMAGES_PER_LISTING} images per listing.")

        # Import compression utilities
        from app.core.image import compress_image
        from app.core.storage import storage
        import uuid

        # Compress main and thumbnail
        main_bytes = compress_image(file_bytes, max_dimension=settings.IMAGE_MAX_DIMENSION, quality=85)
        thumb_bytes = compress_image(file_bytes, max_dimension=settings.THUMBNAIL_DIMENSION, quality=80)

        ext = filename.split(".")[-1].lower()
        if ext not in ("jpg", "jpeg", "png", "heic"):
            ext = "jpg"

        image_uuid = uuid.uuid4().hex
        main_filename = f"listings/{listing_id}_{image_uuid}.{ext}"
        thumb_filename = f"listings/{listing_id}_{image_uuid}_thumb.{ext}"

        image_url = await storage.upload_file(main_bytes, main_filename, "image/jpeg")
        thumbnail_url = await storage.upload_file(thumb_bytes, thumb_filename, "image/jpeg")

        if not image_url or not thumbnail_url:
            raise BadRequestException("Failed to upload image to storage")

        # Add image to DB
        # If it's the first image, make it cover
        is_cover = len(listing.images) == 0
        sort_order = len(listing.images)

        image = ListingImage(
            listing_id=listing_id,
            image_url=image_url,
            thumbnail_url=thumbnail_url,
            sort_order=sort_order,
            is_cover=is_cover,
        )
        self.db.add(image)
        await self.db.flush()
        
        # Index in search
        try:
            from app.core.search import search_service
            await search_service.index_listing(listing)
        except Exception as e:
            logger.warning(f"Failed to index listing on image upload: {e}")

        return image

    async def update_listing_video(
        self,
        listing_id: UUID,
        user_id: UUID,
        video_url: str,
    ) -> Listing:
        """Update a listing's video_url (only by owner)."""
        result = await self.db.execute(
            select(Listing).where(Listing.id == listing_id)
        )
        listing = result.scalar_one_or_none()
        if not listing:
            raise NotFoundException("Listing not found")
        if listing.user_id != user_id:
            raise ForbiddenException("You can only edit your own listings")

        listing.video_url = video_url
        await self.db.flush()

        try:
            from app.core.search import search_service
            await search_service.index_listing(listing)
        except Exception as e:
            logger.warning(f"Failed to index listing on video upload: {e}")

        return listing

    async def delete_image(self, listing_id: UUID, image_id: UUID, user_id: UUID):
        """Delete a listing image."""
        result = await self.db.execute(
            select(Listing)
            .options(selectinload(Listing.images))
            .where(Listing.id == listing_id)
        )
        listing = result.scalar_one_or_none()
        if not listing:
            raise NotFoundException("Listing not found")
        if listing.user_id != user_id:
            raise ForbiddenException("You can only delete images from your own listings")

        image_result = await self.db.execute(
            select(ListingImage).where(ListingImage.id == image_id)
        )
        image = image_result.scalar_one_or_none()
        if not image or image.listing_id != listing_id:
            raise NotFoundException("Image not found on this listing")

        # Delete from storage
        from app.core.storage import storage
        try:
            await storage.delete_file(image.image_url)
            await storage.delete_file(image.thumbnail_url)
        except Exception as e:
            logger.warning(f"Failed to delete old image files: {e}")

        # Delete from DB
        was_cover = image.is_cover
        await self.db.delete(image)
        await self.db.flush()

        # Re-fetch listing images to update cover/sort_order if needed
        res = await self.db.execute(
            select(Listing).options(selectinload(Listing.images)).where(Listing.id == listing.id)
        )
        listing = res.scalar_one()
        
        if was_cover and len(listing.images) > 0:
            # Elect new cover (first image)
            listing.images[0].is_cover = True
            await self.db.flush()

        # Update sort orders
        for idx, img in enumerate(listing.images):
            img.sort_order = idx
        await self.db.flush()

        # Index in search
        try:
            from app.core.search import search_service
            await search_service.index_listing(listing)
        except Exception as e:
            logger.warning(f"Failed to index listing on image deletion: {e}")

    async def get_comments(self, listing_id: UUID) -> list:
        """Get comments for a listing."""
        from app.modules.listings.models import ListingComment
        from sqlalchemy import desc
        from sqlalchemy.orm import selectinload
        
        result = await self.db.execute(
            select(ListingComment)
            .options(selectinload(ListingComment.user))
            .where(ListingComment.listing_id == listing_id)
            .order_by(desc(ListingComment.created_at))
        )
        comments = result.scalars().all()
        
        # Build responses with user details
        responses = []
        for c in comments:
            responses.append({
                "id": c.id,
                "listing_id": c.listing_id,
                "user_id": c.user_id,
                "content": c.content,
                "created_at": c.created_at,
                "user_name": f"{c.user.first_name or ''} {c.user.last_name or ''}".strip() or c.user.phone or "Foydalanuvchi",
                "user_avatar": c.user.avatar_url,
            })
        return responses

    async def create_comment(self, listing_id: UUID, user_id: UUID, content: str) -> dict:
        """Create a comment on a listing."""
        from app.modules.listings.models import ListingComment
        
        # Verify listing exists
        result = await self.db.execute(
            select(Listing).where(Listing.id == listing_id)
        )
        listing = result.scalar_one_or_none()
        if not listing:
            raise NotFoundException("Listing not found")
            
        comment = ListingComment(
            listing_id=listing_id,
            user_id=user_id,
            content=content,
        )
        self.db.add(comment)
        await self.db.flush()
        
        # Load user details directly to avoid lazy loading issues
        user_result = await self.db.execute(
            select(User).where(User.id == user_id)
        )
        user = user_result.scalar_one()
        
        return {
            "id": comment.id,
            "listing_id": comment.listing_id,
            "user_id": comment.user_id,
            "content": comment.content,
            "created_at": comment.created_at,
            "user_name": f"{user.first_name or ''} {user.last_name or ''}".strip() or user.phone or "Foydalanuvchi",
            "user_avatar": user.avatar_url,
        }

