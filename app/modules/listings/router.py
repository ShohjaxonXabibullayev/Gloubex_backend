from datetime import datetime, timezone
from typing import Optional, List
from uuid import UUID

from fastapi import APIRouter, Depends, Query, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.core.pagination import APIResponse
from app.modules.auth.dependencies import get_current_user, get_optional_user
from app.modules.auth.models import User
from app.modules.listings.service import ListingService
from app.modules.listings.schemas import (
    ListingCreateRequest,
    ListingUpdateRequest,
    ListingResponse,
    ListingImageResponse,
    ListingCommentCreateRequest,
    ListingCommentResponse,
    ListingReportRequest,
)

router = APIRouter(prefix="/listings", tags=["Listings"])


@router.get(
    "",
    summary="List active listings",
    description="Get paginated list of active listings with filters.",
)
async def list_listings(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    category_id: Optional[int] = Query(None),
    min_price: Optional[float] = Query(None, ge=0),
    max_price: Optional[float] = Query(None, ge=0),
    condition: Optional[str] = Query(None, pattern=r"^(new|used|excellent)$"),
    region: Optional[str] = Query(None),
    market: Optional[str] = Query(None),
    currency: Optional[str] = Query(None),
    is_promoted: Optional[bool] = Query(None),
    sort_by: str = Query("newest", pattern=r"^(newest|price_asc|price_desc|popular)$"),
    q: Optional[str] = Query(None, min_length=2, max_length=100),
    current_user: Optional[User] = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    """List active listings with filters and pagination."""
    service = ListingService(db)
    viewer_id = current_user.id if current_user else None
    result = await service.list_listings(
        page=page,
        page_size=page_size,
        category_id=category_id,
        min_price=min_price,
        max_price=max_price,
        condition=condition,
        region=region,
        market=market,
        currency=currency,
        is_promoted=is_promoted,
        sort_by=sort_by,
        search_query=q,
        viewer_id=viewer_id,
    )
    return result


@router.get(
    "/my",
    summary="My listings",
    description="Get current user's listings.",
)
async def my_listings(
    status: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get current user's listings."""
    service = ListingService(db)
    return await service.get_user_listings(
        user_id=current_user.id,
        status=status,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/{listing_id}",
    summary="Get listing details",
    description="Get full listing details with seller info.",
)
async def get_listing(
    listing_id: UUID,
    current_user: Optional[User] = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    """Get listing details."""
    service = ListingService(db)
    viewer_id = current_user.id if current_user else None
    data = await service.get_listing(
        listing_id=listing_id,
        viewer_id=viewer_id,
    )
    listing = data["listing"]
    seller = data["seller"]

    return {
        "id": str(listing.id),
        "user_id": str(listing.user_id),
        "category_id": listing.category_id,
        "title": listing.title,
        "description": listing.description,
        "price": listing.price,
        "currency": listing.currency,
        "is_negotiable": listing.is_negotiable,
        "condition": listing.condition,
        "status": listing.status,
        "latitude": listing.latitude,
        "longitude": listing.longitude,
        "region": listing.region,
        "city": listing.city,
        "country": getattr(listing, 'country', None),
        "market": getattr(listing, 'market', None),
        "shop_number": getattr(listing, 'shop_number', None),
        "contact_type": listing.contact_type,
        "contact_phone": getattr(listing, 'contact_phone', None),
        "video_url": getattr(listing, 'video_url', None),
        "seller_phone": getattr(listing, 'contact_phone', None) or (seller.phone if seller else None),
        "views_count": listing.views_count,
        "favorites_count": listing.favorites_count,
        "images": [
            {
                "id": str(img.id),
                "image_url": img.image_url,
                "thumbnail_url": img.thumbnail_url,
                "sort_order": img.sort_order,
                "is_cover": img.is_cover,
            }
            for img in listing.images
        ],
        "created_at": listing.created_at.isoformat(),
        "updated_at": listing.updated_at.isoformat(),
        "promoted_until": listing.promoted_until.isoformat() if listing.promoted_until else None,
        "is_promoted": bool(listing.promoted_until and (listing.promoted_until.replace(tzinfo=timezone.utc) if listing.promoted_until.tzinfo is None else listing.promoted_until) > datetime.now(timezone.utc)),
        "is_top": bool(listing.promoted_until and (listing.promoted_until.replace(tzinfo=timezone.utc) if listing.promoted_until.tzinfo is None else listing.promoted_until) > datetime.now(timezone.utc)),
        "seller_name": f"{seller.first_name} {seller.last_name or ''}".strip() if seller else None,
        "seller_avatar": seller.avatar_url if seller else None,
        "seller_rating": seller.rating if seller else None,
        "is_favorited": data["is_favorited"],
        "attributes": listing.attributes,
    }


@router.post(
    "",
    summary="Create listing",
    description="Create a new product listing.",
)
async def create_listing(
    data: ListingCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new listing."""
    import logging
    logger = logging.getLogger("listings.router")
    logger.info(f"[CREATE-LISTING] Received contact_phone={data.contact_phone!r} from user={current_user.id}")
    logger.info(f"[CREATE-LISTING] Full data: {data.model_dump()}")
    service = ListingService(db)
    listing = await service.create_listing(
        user_id=current_user.id,
        data=data,
    )
    logger.info(f"[CREATE-LISTING] Saved listing {listing.id}, contact_phone in DB={listing.contact_phone!r}")
    return {
        "id": str(listing.id),
        "status": listing.status,
        "message": "Listing created successfully",
    }


@router.patch(
    "/{listing_id}",
    summary="Update listing",
    description="Update an existing listing (owner only).",
)
async def update_listing(
    listing_id: UUID,
    data: ListingUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update a listing."""
    service = ListingService(db)
    listing = await service.update_listing(
        listing_id=listing_id,
        user_id=current_user.id,
        data=data,
    )
    return {"id": str(listing.id), "message": "Listing updated successfully"}


@router.delete(
    "/{listing_id}",
    summary="Delete listing",
    description="Archive/delete a listing (owner only).",
)
async def delete_listing(
    listing_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete (archive) a listing."""
    service = ListingService(db)
    await service.delete_listing(
        listing_id=listing_id,
        user_id=current_user.id,
    )
    return APIResponse(message="Listing deleted successfully")


@router.post(
    "/{listing_id}/mark-sold",
    summary="Mark as sold",
    description="Mark a listing as sold (owner only).",
)
async def mark_sold(
    listing_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Mark listing as sold."""
    service = ListingService(db)
    await service.mark_sold(
        listing_id=listing_id,
        user_id=current_user.id,
    )
    return APIResponse(message="Listing marked as sold")


# --- Favorites ---

@router.post(
    "/{listing_id}/favorite",
    summary="Toggle favorite",
    description="Add or remove a listing from favorites.",
)
async def toggle_favorite(
    listing_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Toggle favorite status."""
    service = ListingService(db)
    is_favorited = await service.toggle_favorite(
        listing_id=listing_id,
        user_id=current_user.id,
    )
    return {
        "is_favorited": is_favorited,
        "message": "Added to favorites" if is_favorited else "Removed from favorites",
    }


@router.get(
    "/user/favorites",
    summary="My favorites",
    description="Get current user's favorite listings.",
)
async def get_favorites(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get user's favorite listings."""
    service = ListingService(db)
    return await service.get_favorites(
        user_id=current_user.id,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/{listing_id}/images",
    response_model=ListingImageResponse,
    summary="Upload listing image",
    description="Upload a new image for a listing. Maximum 10 images.",
)
async def upload_listing_image(
    listing_id: UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Upload an image to the listing."""
    if not file.content_type or not file.content_type.startswith("image/"):
        from app.core.exceptions import BadRequestException
        raise BadRequestException("File must be an image.")

    file_bytes = await file.read()
    if len(file_bytes) > settings.MAX_IMAGE_SIZE_MB * 1024 * 1024:
        from app.core.exceptions import BadRequestException
        raise BadRequestException(f"Image file size must be less than {settings.MAX_IMAGE_SIZE_MB}MB.")

    service = ListingService(db)
    return await service.upload_image(
        listing_id=listing_id,
        user_id=current_user.id,
        file_bytes=file_bytes,
        filename=file.filename or "image.jpg",
    )


@router.post(
    "/{listing_id}/video",
    summary="Upload listing video",
    description="Upload a product video for a listing.",
)
async def upload_listing_video(
    listing_id: UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Upload a video for the listing."""
    file_bytes = await file.read()
    if len(file_bytes) > 50 * 1024 * 1024:
        from app.core.exceptions import BadRequestException
        raise BadRequestException("Video file size must be less than 50MB.")

    ext = "mp4"
    if file.filename and "." in file.filename:
        ext = file.filename.rsplit(".", 1)[1].lower()

    filename = f"listings/{listing_id}/video_{uuid.uuid4().hex[:8]}.{ext}"
    from app.core.storage import storage
    video_url = await storage.upload_file(file_bytes, filename, file.content_type or "video/mp4")

    service = ListingService(db)
    await service.update_listing_video(
        listing_id=listing_id,
        user_id=current_user.id,
        video_url=video_url,
    )
    return {"video_url": video_url, "message": "Video uploaded successfully"}


@router.post(
    "/upload-media",
    summary="Pre-upload media file (image or video) in background",
    description="Uploads a file directly to storage and returns the public media URL."
)
async def upload_media_file(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """Pre-upload media file (image or video) in background before listing creation."""
    from app.core.storage import storage
    from app.core.exceptions import BadRequestException
    import uuid
    import time

    if not file:
        raise BadRequestException("No file provided.")

    start_time = time.time()

    # Read file in chunks for better memory efficiency with large videos
    chunks = []
    total_size = 0
    chunk_size = 1024 * 1024  # 1MB chunks
    while True:
        chunk = await file.read(chunk_size)
        if not chunk:
            break
        chunks.append(chunk)
        total_size += len(chunk)
        # Early size check to fail fast
        if total_size > 50 * 1024 * 1024:
            raise BadRequestException("File size must be less than 50MB.")

    file_bytes = b"".join(chunks)
    read_time = time.time() - start_time

    ext = file.filename.split(".")[-1].lower() if file.filename and "." in file.filename else "bin"
    filename = f"preupload/{current_user.id}/{uuid.uuid4().hex[:12]}.{ext}"

    content_type = file.content_type or "application/octet-stream"
    if "video" in content_type or ext in ["mp4", "mov", "avi", "mkv", "3gp", "webm"]:
        media_type = "video"
    else:
        media_type = "image"
        if total_size > 15 * 1024 * 1024:
            raise BadRequestException("Image file size must be less than 15MB.")

    upload_start = time.time()
    media_url = await storage.upload_file(file_bytes, filename, content_type)
    upload_time = time.time() - upload_start
    total_time = time.time() - start_time

    import logging
    logger = logging.getLogger(__name__)
    logger.info(
        f"[UPLOAD-MEDIA] {media_type} ({total_size / 1024:.1f}KB) "
        f"read={read_time:.2f}s upload={upload_time:.2f}s total={total_time:.2f}s"
    )

    if not media_url:
        raise BadRequestException("Failed to upload media to storage.")

    return {
        "url": media_url,
        "media_type": media_type,
        "size_kb": round(total_size / 1024, 1),
        "upload_time_ms": round(total_time * 1000),
        "message": "Media uploaded successfully"
    }


@router.delete(
    "/{listing_id}/images/{image_id}",
    summary="Delete listing image",
    description="Delete an image from a listing.",
)
async def delete_listing_image(
    listing_id: UUID,
    image_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete an image from the listing."""
    service = ListingService(db)
    await service.delete_image(
        listing_id=listing_id,
        image_id=image_id,
        user_id=current_user.id,
    )
    return APIResponse(message="Image deleted successfully")


@router.get(
    "/{listing_id}/comments",
    response_model=List[ListingCommentResponse],
    summary="Get listing comments",
    description="Retrieve a list of comments for a specific listing.",
)
async def get_listing_comments(
    listing_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    service = ListingService(db)
    return await service.get_comments(listing_id=listing_id)


@router.post(
    "/{listing_id}/comments",
    response_model=ListingCommentResponse,
    summary="Add comment to listing",
    description="Add a new comment/review to a listing.",
)
async def add_listing_comment(
    listing_id: UUID,
    request: ListingCommentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = ListingService(db)
    return await service.create_comment(
        listing_id=listing_id,
        user_id=current_user.id,
        content=request.content,
    )


@router.post(
    "/{listing_id}/report",
    summary="Report a listing",
    description="Report objectionable listing content for moderation (Apple Guideline 1.2.0).",
)
async def report_listing(
    listing_id: UUID,
    body: ListingReportRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select
    from app.core.exceptions import NotFoundException
    from app.modules.chat.models import Report
    from app.modules.listings.models import Listing

    stmt = select(Listing).where(Listing.id == listing_id)
    res = await db.execute(stmt)
    listing = res.scalar_one_or_none()
    if not listing:
        raise NotFoundException("Listing not found.")

    report = Report(
        reporter_id=current_user.id,
        listing_id=listing.id,
        reported_user_id=listing.user_id,
        reason=body.reason,
        description=body.details,
    )
    db.add(report)
    await db.commit()
    return {"status": "success", "message": "Shikoyat qabul qilindi."}

