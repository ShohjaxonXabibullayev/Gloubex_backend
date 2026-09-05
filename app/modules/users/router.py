import uuid
from fastapi import APIRouter, Depends, UploadFile, File, Form, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.users.schemas import (
    UserResponse,
    UserUpdateRequest,
    DeviceRegisterRequest,
    RateSellerRequest,
    UserReportRequest,
)
from app.modules.users.service import UserService
from app.core.exceptions import NotFoundException, BadRequestException

router = APIRouter(prefix="/users", tags=["Users"])

@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get current user profile",
    description="Retrieve the profile of the currently logged-in user.",
)
async def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.get(
    "/me/stats",
    summary="Get current user stats",
    description="Retrieve counts of user's listings, favorites, and unread chat messages.",
)
async def get_my_stats(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.modules.listings.models import Listing, Favorite
    from app.modules.chat.models import Conversation, Message
    from sqlalchemy import select, func, or_, and_

    # Listings Count (excluding archived)
    listings_res = await db.execute(
        select(func.count()).select_from(Listing).where(
            and_(Listing.user_id == current_user.id, Listing.status != "archived")
        )
    )
    listings_count = listings_res.scalar() or 0

    # Favorites Count
    favs_res = await db.execute(
        select(func.count()).select_from(Favorite).where(Favorite.user_id == current_user.id)
    )
    favorites_count = favs_res.scalar() or 0

    # Unread Messages Count
    unread_res = await db.execute(
        select(func.count(Message.id))
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(
            and_(
                or_(Conversation.buyer_id == current_user.id, Conversation.seller_id == current_user.id),
                Message.sender_id != current_user.id,
                Message.status != "read"
            )
        )
    )
    unread_messages_count = unread_res.scalar() or 0

    # Chats Count (number of people/conversations chatted with)
    chats_res = await db.execute(
        select(func.count()).select_from(Conversation).where(
            or_(Conversation.buyer_id == current_user.id, Conversation.seller_id == current_user.id)
        )
    )
    chats_count = chats_res.scalar() or 0

    return {
        "listings_count": listings_count,
        "favorites_count": favorites_count,
        "unread_messages_count": unread_messages_count,
        "chats_count": chats_count,
    }



@router.delete(
    "/me",
    summary="Delete current account",
    description=(
        "Permanently delete the logged-in user's account and all associated "
        "data (listings, chats, favorites, orders, ratings). This cannot be "
        "undone. Required by App Store guideline 5.1.1(v)."
    ),
)
async def delete_me(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = UserService(db)
    await service.delete_account(current_user)
    return {"success": True, "message": "Account permanently deleted."}


@router.patch(
    "/me",
    response_model=UserResponse,
    summary="Update current user profile",
    description="Update fields in the currently logged-in user's profile.",
)
async def update_me(
    request: UserUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = UserService(db)
    return await service.update_profile(current_user, request)

@router.post(
    "/me/avatar",
    response_model=UserResponse,
    summary="Upload avatar",
    description="Upload a new profile avatar for the currently logged-in user.",
)
async def upload_avatar(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not file.content_type or not file.content_type.startswith("image/"):
        raise BadRequestException("File must be an image.")

    file_bytes = await file.read()
    if len(file_bytes) > 5 * 1024 * 1024:
        raise BadRequestException("Avatar image file size must be less than 5MB.")

    service = UserService(db)
    try:
        updated_user = await service.update_avatar(
            user=current_user,
            file_bytes=file_bytes,
            file_name=file.filename or "avatar.jpg",
        )
        return updated_user
    except Exception as e:
        raise BadRequestException(f"Failed to process and upload avatar: {str(e)}")

@router.get(
    "/{user_id}",
    response_model=UserResponse,
    summary="Get user profile",
    description="Retrieve public profile of a user by ID.",
)
async def get_user_profile(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    service = UserService(db)
    user = await service.get_user_by_id(user_id)
    if not user:
        raise NotFoundException("User not found.")
    return user

@router.post(
    "/{user_id}/follow",
    summary="Toggle follow status",
    description="Follow or unfollow a user/seller.",
)
async def toggle_follow(
    user_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = UserService(db)
    is_following = await service.toggle_follow(
        follower_id=current_user.id,
        followed_id=user_id,
    )
    return {
        "is_following": is_following,
        "message": "Obuna bo'lindi" if is_following else "Obuna bekor qilindi",
    }

@router.get(
    "/{user_id}/followers",
    summary="Get user followers",
    description="Get list of users following this user.",
)
async def get_followers(
    user_id: uuid.UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    service = UserService(db)
    return await service.get_followers(user_id=user_id, page=page, page_size=page_size)

@router.get(
    "/{user_id}/following",
    summary="Get followed users",
    description="Get list of users followed by this user.",
)
async def get_following(
    user_id: uuid.UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    service = UserService(db)
    return await service.get_following(user_id=user_id, page=page, page_size=page_size)

@router.get(
    "/{user_id}/is-following",
    summary="Check follow status",
    description="Check if current logged in user follows user_id.",
)
async def check_follow_status(
    user_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = UserService(db)
    is_following = await service.is_following(
        follower_id=current_user.id,
        followed_id=user_id,
    )
    return {"is_following": is_following}

@router.post(
    "/me/verification",
    response_model=UserResponse,
    summary="Submit verification details",
    description="Submit passport, PINFL, and selfie photo for profile verification.",
)
async def submit_verification(
    passport: str = Form(...),
    pinfl: str = Form(...),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not file.content_type or not file.content_type.startswith("image/"):
        raise BadRequestException("Selfie file must be an image.")

    file_bytes = await file.read()
    service = UserService(db)
    return await service.submit_verification(
        user=current_user,
        passport=passport,
        pinfl=pinfl,
        file_bytes=file_bytes,
        file_name=file.filename or "selfie.jpg",
    )

@router.get(
    "/me/verification",
    summary="Get verification details",
    description="Retrieve verification details and status for current user.",
)
async def get_verification(
    current_user: User = Depends(get_current_user),
):
    return {
        "identity_status": current_user.identity_status,
        "passport_series_number": current_user.passport_series_number,
        "pinfl": current_user.pinfl,
        "self_photo_url": current_user.self_photo_url,
        "verification_submitted_at": current_user.verification_submitted_at.isoformat() if current_user.verification_submitted_at else None,
        "verification_reviewed_at": current_user.verification_reviewed_at.isoformat() if current_user.verification_reviewed_at else None,
        "verification_reject_reason": current_user.verification_reject_reason,
    }

@router.get(
    "/{user_id}/listings",
    summary="Get user listings",
    description="Retrieve all active listings created by a specific user.",
)
async def get_user_listings_endpoint(
    user_id: uuid.UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    from app.modules.listings.service import ListingService
    service = ListingService(db)
    return await service.get_user_listings(
        user_id=user_id,
        status="active",
        page=page,
        page_size=page_size,
    )


@router.post(
    "/me/devices",
    summary="Register device token",
    description="Register FCM push notification token for the logged in user.",
)
async def register_device_token(
    request: DeviceRegisterRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = UserService(db)
    device = await service.register_device(
        user_id=current_user.id,
        fcm_token=request.fcm_token,
        device_type=request.device_type,
        device_info=request.device_info,
    )
    return {"success": True, "message": "Device token registered successfully", "device_id": str(device.id)}


@router.delete(
    "/me/devices/{fcm_token}",
    summary="Unregister device token",
    description="Remove FCM push notification token.",
)
async def unregister_device_token(
    fcm_token: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = UserService(db)
    success = await service.unregister_device(
        user_id=current_user.id,
        fcm_token=fcm_token,
    )
    if not success:
        raise NotFoundException("Device token not found.")
    return {"success": True, "message": "Device token unregistered successfully"}


@router.post(
    "/{user_id}/rate",
    summary="Rate a seller",
    description="Rate a seller from 1 to 5 stars.",
)
async def rate_seller_endpoint(
    user_id: uuid.UUID,
    request: RateSellerRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = UserService(db)
    return await service.rate_seller(
        seller_id=user_id,
        rater_id=current_user.id,
        rating_val=request.rating,
        feedback=request.feedback,
    )


@router.post(
    "/{user_id}/report",
    summary="Report a user",
    description="Report abusive or objectionable user (Apple Guideline 1.2.0).",
)
async def report_user_endpoint(
    user_id: uuid.UUID,
    body: UserReportRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.modules.chat.models import Report

    report = Report(
        reporter_id=current_user.id,
        reported_user_id=user_id,
        reason=body.reason,
        description=body.details,
    )
    db.add(report)
    await db.commit()
    return {"status": "success", "message": "Foydalanuvchi ustidan shikoyat qabul qilindi."}


@router.post(
    "/{user_id}/block",
    summary="Block a user",
    description="Block a user (Apple Guideline 1.2.0).",
)
async def block_user_endpoint(
    user_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select, or_, and_
    from app.modules.chat.models import Conversation

    # If there is a conversation between them, block it as well
    stmt = select(Conversation).where(
        or_(
            and_(Conversation.buyer_id == current_user.id, Conversation.seller_id == user_id),
            and_(Conversation.seller_id == current_user.id, Conversation.buyer_id == user_id),
        )
    )
    res = await db.execute(stmt)
    convs = res.scalars().all()
    for conv in convs:
        conv.is_blocked = True

    await db.commit()
    return {"status": "success", "message": "Foydalanuvchi bloklandi."}


