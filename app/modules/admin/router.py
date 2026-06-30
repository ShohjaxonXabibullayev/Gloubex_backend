import uuid
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_

from app.database import get_db
from app.modules.auth.dependencies import require_admin
from app.modules.auth.models import User
from app.modules.listings.models import Listing
from app.modules.notifications.service import NotificationService
from app.core.exceptions import NotFoundException, BadRequestException
from app.core.search import search_service

router = APIRouter(prefix="/admin", tags=["Admin"])



from pydantic import BaseModel

class RejectBody(BaseModel):
    reason: str

class BlockBody(BaseModel):
    is_active: bool


@router.get(
    "/dashboard",
    summary="Admin dashboard stats",
)
async def get_dashboard_stats(
    current_admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    # Total Users
    total_users_res = await db.execute(select(func.count()).select_from(User))
    total_users = total_users_res.scalar() or 0

    # Total Listings
    total_listings_res = await db.execute(select(func.count()).select_from(Listing))
    total_listings = total_listings_res.scalar() or 0

    # Active Listings
    active_listings_res = await db.execute(
        select(func.count()).select_from(Listing).where(Listing.status == "active")
    )
    active_listings = active_listings_res.scalar() or 0

    # Pending Listings
    pending_listings_res = await db.execute(
        select(func.count()).select_from(Listing).where(Listing.status == "pending")
    )
    pending_listings = pending_listings_res.scalar() or 0

    # Pending Verifications
    pending_verif_res = await db.execute(
        select(func.count()).select_from(User).where(User.identity_status == "pending")
    )
    pending_verifications = pending_verif_res.scalar() or 0

    return {
        "total_users": total_users,
        "total_listings": total_listings,
        "active_listings": active_listings,
        "pending_listings": pending_listings,
        "pending_verifications": pending_verifications,
    }


@router.get(
    "/listings/pending",
    summary="Get pending listings for moderation",
)
async def get_pending_listings(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    offset = (page - 1) * page_size
    
    count_stmt = select(func.count()).select_from(Listing).where(Listing.status == "pending")
    count_res = await db.execute(count_stmt)
    total = count_res.scalar() or 0

    stmt = (
        select(Listing)
        .where(Listing.status == "pending")
        .order_by(Listing.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    res = await db.execute(stmt)
    listings = res.scalars().all()

    # Reuse listing serialization schema if possible or serialize directly
    items = []
    for l in listings:
        items.append({
            "id": str(l.id),
            "user_id": str(l.user_id),
            "category_id": str(l.category_id) if l.category_id else None,
            "title": l.title,
            "description": l.description,
            "price": l.price,
            "currency": l.currency,
            "status": l.status,
            "created_at": l.created_at.isoformat() if l.created_at else None,
        })

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.patch(
    "/listings/{listing_id}/approve",
    summary="Approve listing",
)
async def approve_listing(
    listing_id: uuid.UUID,
    current_admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Listing).where(Listing.id == listing_id)
    res = await db.execute(stmt)
    listing = res.scalar_one_or_none()
    if not listing:
        raise NotFoundException("Listing not found.")

    listing.status = "active"
    await db.flush()

    # Index in Meilisearch
    try:
        await search_service.index_listing(listing)
    except Exception as e:
        # Don't fail the request, just log
        pass

    # Create notification and push
    notif_service = NotificationService(db)
    await notif_service.create(
        user_id=listing.user_id,
        notification_type="listing_approved",
        title="E'loningiz tasdiqlandi! 🎉",
        body=f"'{listing.title}' e'loni moderatsiyadan o'tdi va faollashtirildi.",
        data={"listing_id": str(listing.id), "click_action": "listing"},
        send_push=True,
    )

    return {"success": True, "message": "Listing approved successfully."}


@router.patch(
    "/listings/{listing_id}/reject",
    summary="Reject listing",
)
async def reject_listing(
    listing_id: uuid.UUID,
    body: RejectBody,
    current_admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Listing).where(Listing.id == listing_id)
    res = await db.execute(stmt)
    listing = res.scalar_one_or_none()
    if not listing:
        raise NotFoundException("Listing not found.")

    listing.status = "rejected"
    await db.flush()

    # Remove from Meilisearch
    try:
        await search_service.remove_listing(listing_id)
    except Exception:
        pass

    # Create notification and push
    notif_service = NotificationService(db)
    await notif_service.create(
        user_id=listing.user_id,
        notification_type="listing_rejected",
        title="E'loningiz rad etildi ⚠️",
        body=f"'{listing.title}' e'loni rad etildi. Sabab: {body.reason}",
        data={"listing_id": str(listing.id), "reject_reason": body.reason},
        send_push=True,
    )

    return {"success": True, "message": "Listing rejected successfully."}


@router.get(
    "/users",
    summary="Get all users (search/filter)",
)
async def get_users(
    search: Optional[str] = Query(None),
    role: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    offset = (page - 1) * page_size
    
    # Build filter conditions
    filters = []
    if role:
        filters.append(User.role == role)
    if search:
        search_filter = or_(
            User.first_name.ilike(f"%{search}%"),
            User.last_name.ilike(f"%{search}%"),
            User.phone.ilike(f"%{search}%"),
            User.email.ilike(f"%{search}%"),
        )
        filters.append(search_filter)

    count_stmt = select(func.count()).select_from(User)
    if filters:
        count_stmt = count_stmt.where(and_(*filters))
    
    count_res = await db.execute(count_stmt)
    total = count_res.scalar() or 0

    stmt = select(User).order_by(User.created_at.desc())
    if filters:
        stmt = stmt.where(and_(*filters))
    
    stmt = stmt.offset(offset).limit(page_size)
    res = await db.execute(stmt)
    users = res.scalars().all()

    items = []
    for u in users:
        items.append({
            "id": str(u.id),
            "phone": u.phone,
            "first_name": u.first_name,
            "last_name": u.last_name,
            "email": u.email,
            "avatar_url": u.avatar_url,
            "role": u.role,
            "is_active": u.is_active,
            "is_verified": u.is_verified,
            "identity_status": u.identity_status,
            "created_at": u.created_at.isoformat() if u.created_at else None,
        })

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.patch(
    "/users/{user_id}/block",
    summary="Block or unblock user",
)
async def block_user(
    user_id: uuid.UUID,
    body: BlockBody,
    current_admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    if user_id == current_admin.id:
        raise BadRequestException("Siz o'zingizni bloklay olmaysiz.")

    stmt = select(User).where(User.id == user_id)
    res = await db.execute(stmt)
    user = res.scalar_one_or_none()
    if not user:
        raise NotFoundException("Foydalanuvchi topilmadi.")

    user.is_active = body.is_active
    await db.flush()

    return {
        "success": True,
        "message": f"Foydalanuvchi {'faollashtirildi' if body.is_active else 'bloklandi'}."
    }


@router.get(
    "/verifications/pending",
    summary="Get pending verification requests",
)
async def get_pending_verifications(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    offset = (page - 1) * page_size

    count_stmt = select(func.count()).select_from(User).where(User.identity_status == "pending")
    count_res = await db.execute(count_stmt)
    total = count_res.scalar() or 0

    stmt = (
        select(User)
        .where(User.identity_status == "pending")
        .order_by(User.verification_submitted_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    res = await db.execute(stmt)
    users = res.scalars().all()

    items = []
    for u in users:
        items.append({
            "id": str(u.id),
            "phone": u.phone,
            "first_name": u.first_name,
            "last_name": u.last_name,
            "passport_series_number": u.passport_series_number,
            "pinfl": u.pinfl,
            "self_photo_url": u.self_photo_url,
            "verification_submitted_at": u.verification_submitted_at.isoformat() if u.verification_submitted_at else None,
        })

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.patch(
    "/verifications/{user_id}/approve",
    summary="Approve user verification",
)
async def approve_verification(
    user_id: uuid.UUID,
    current_admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(User).where(User.id == user_id)
    res = await db.execute(stmt)
    user = res.scalar_one_or_none()
    if not user:
        raise NotFoundException("Foydalanuvchi topilmadi.")

    user.identity_status = "verified"
    user.is_verified = True
    user.verification_reviewed_at = datetime.now(timezone.utc)
    await db.flush()

    # Create notification and push
    notif_service = NotificationService(db)
    await notif_service.create(
        user_id=user.id,
        notification_type="system",
        title="Shaxsingiz tasdiqlandi! ✅",
        body="Tabriklaymiz, profilingiz muvaffaqiyatli verifikatsiyadan o'tdi.",
        data={"click_action": "profile"},
        send_push=True,
    )

    return {"success": True, "message": "User verification approved successfully."}


@router.patch(
    "/verifications/{user_id}/reject",
    summary="Reject user verification",
)
async def reject_verification(
    user_id: uuid.UUID,
    body: RejectBody,
    current_admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(User).where(User.id == user_id)
    res = await db.execute(stmt)
    user = res.scalar_one_or_none()
    if not user:
        raise NotFoundException("Foydalanuvchi topilmadi.")

    user.identity_status = "rejected"
    user.is_verified = False
    user.verification_reject_reason = body.reason
    user.verification_reviewed_at = datetime.now(timezone.utc)
    await db.flush()

    # Create notification and push
    notif_service = NotificationService(db)
    await notif_service.create(
        user_id=user.id,
        notification_type="system",
        title="Verifikatsiya rad etildi ❌",
        body=f"Profilingiz verifikatsiya qilinishi rad etildi. Sabab: {body.reason}",
        data={"click_action": "profile", "reject_reason": body.reason},
        send_push=True,
    )

    return {"success": True, "message": "User verification rejected successfully."}
