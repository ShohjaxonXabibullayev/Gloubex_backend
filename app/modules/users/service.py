import logging
import uuid
import re
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, func

from app.modules.auth.models import User, Follower, Device
from app.modules.users.schemas import UserUpdateRequest
from app.core.image import compress_image
from app.core.storage import storage
from app.core.exceptions import NotFoundException, BadRequestException

logger = logging.getLogger(__name__)

class UserService:
    """User profile management service."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def update_profile(self, user: User, data: UserUpdateRequest) -> User:
        """Update user profile fields."""
        update_data = data.model_dump(exclude_unset=True)

        for key, value in update_data.items():
            setattr(user, key, value)

        await self.db.flush()
        await self.db.refresh(user)
        return user

    async def update_avatar(self, user: User, file_bytes: bytes, file_name: str) -> User:
        """Compress, upload, and update user avatar."""
        compressed_bytes = compress_image(file_bytes, max_dimension=300, quality=85)

        ext = file_name.split(".")[-1].lower()
        if ext not in ("jpg", "jpeg", "png"):
            ext = "jpg"
        unique_filename = f"avatars/{user.id}_{uuid.uuid4().hex}.{ext}"

        avatar_url = await storage.upload_file(
            file_data=compressed_bytes,
            object_name=unique_filename,
            content_type="image/jpeg",
        )

        if not avatar_url:
            raise Exception("Failed to upload avatar to storage")

        if user.avatar_url:
            try:
                await storage.delete_file(user.avatar_url)
            except Exception as e:
                logger.warning(f"Failed to delete old avatar {user.avatar_url}: {e}")

        user.avatar_url = avatar_url
        await self.db.flush()
        await self.db.refresh(user)

        return user

    async def get_user_by_id(self, user_id: uuid.UUID) -> Optional[User]:
        """Fetch user details by ID."""
        result = await self.db.execute(
            select(User).where(User.id == user_id)
        )
        return result.scalar_one_or_none()

    async def toggle_follow(self, follower_id: uuid.UUID, followed_id: uuid.UUID) -> bool:
        """Toggle follow status. Returns True if followed, False if unfollowed."""
        if follower_id == followed_id:
            raise BadRequestException("Siz o'zingizga obuna bo'la olmaysiz.")

        # Check followed user exists
        followed_user = await self.get_user_by_id(followed_id)
        if not followed_user:
            raise NotFoundException("Obuna bo'linayotgan foydalanuvchi topilmadi.")

        # Check if already following
        stmt = select(Follower).where(
            and_(
                Follower.follower_id == follower_id,
                Follower.followed_id == followed_id,
            )
        )
        res = await self.db.execute(stmt)
        existing = res.scalar_one_or_none()

        if existing:
            await self.db.delete(existing)
            # Decrement followed user reviews_count or handle stats if needed (currently using ratings/reviews)
            await self.db.flush()
            return False
        else:
            new_follower = Follower(follower_id=follower_id, followed_id=followed_id)
            self.db.add(new_follower)
            await self.db.flush()
            return True

    async def is_following(self, follower_id: uuid.UUID, followed_id: uuid.UUID) -> bool:
        """Check if follower_id follows followed_id."""
        stmt = select(Follower).where(
            and_(
                Follower.follower_id == follower_id,
                Follower.followed_id == followed_id,
            )
        )
        res = await self.db.execute(stmt)
        return res.scalar_one_or_none() is not None

    async def get_followers(self, user_id: uuid.UUID, page: int = 1, page_size: int = 20) -> dict:
        """Get list of users following the given user."""
        stmt = (
            select(User)
            .join(Follower, Follower.follower_id == User.id)
            .where(Follower.followed_id == user_id)
            .order_by(Follower.created_at.desc())
        )

        # Count total
        count_stmt = select(func.count()).select_from(stmt.subquery())
        count_res = await self.db.execute(count_stmt)
        total = count_res.scalar() or 0

        # Pagination
        offset = (page - 1) * page_size
        stmt = stmt.offset(offset).limit(page_size)
        res = await self.db.execute(stmt)
        users = res.scalars().all()

        return {
            "items": users,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size,
        }

    async def get_following(self, user_id: uuid.UUID, page: int = 1, page_size: int = 20) -> dict:
        """Get list of users followed by the given user."""
        stmt = (
            select(User)
            .join(Follower, Follower.followed_id == User.id)
            .where(Follower.follower_id == user_id)
            .order_by(Follower.created_at.desc())
        )

        # Count total
        count_stmt = select(func.count()).select_from(stmt.subquery())
        count_res = await self.db.execute(count_stmt)
        total = count_res.scalar() or 0

        # Pagination
        offset = (page - 1) * page_size
        stmt = stmt.offset(offset).limit(page_size)
        res = await self.db.execute(stmt)
        users = res.scalars().all()

        return {
            "items": users,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size,
        }

    async def submit_verification(
        self,
        user: User,
        passport: str,
        pinfl: str,
        file_bytes: bytes,
        file_name: str,
    ) -> User:
        """Submit verification request with selfie photo, passport, and pinfl."""
        # Simple validation
        if not re.match(r"^[A-Z]{2}\d{7}$", passport.upper().strip().replace(" ", "")):
            raise BadRequestException("Pasport seriyasi va raqami noto'g'ri (masalan: AA1234567).")
        if not re.match(r"^\d{14}$", pinfl.strip()):
            raise BadRequestException("PINFL 14 ta raqamdan iborat bo'lishi kerak.")

        # Compress and upload selfie photo
        compressed_bytes = compress_image(file_bytes, max_dimension=800, quality=80)
        ext = file_name.split(".")[-1].lower()
        if ext not in ("jpg", "jpeg", "png"):
            ext = "jpg"
        
        unique_filename = f"verifications/{user.id}_{uuid.uuid4().hex}.{ext}"
        self_photo_url = await storage.upload_file(
            file_data=compressed_bytes,
            object_name=unique_filename,
            content_type="image/jpeg",
        )

        if not self_photo_url:
            raise Exception("Rasm yuklashda xatolik yuz berdi.")

        # Delete old verification photo if exists
        if user.self_photo_url:
            try:
                await storage.delete_file(user.self_photo_url)
            except Exception as e:
                logger.warning(f"Failed to delete old verification photo {user.self_photo_url}: {e}")

        # Update columns
        user.passport_series_number = passport.upper().strip().replace(" ", "")
        user.pinfl = pinfl.strip()
        user.self_photo_url = self_photo_url
        user.identity_status = "pending"
        user.verification_submitted_at = datetime.now(timezone.utc)
        user.verification_reject_reason = None

        await self.db.flush()
        await self.db.refresh(user)
        return user

    async def register_device(
        self,
        user_id: uuid.UUID,
        fcm_token: str,
        device_type: str,
        device_info: Optional[str] = None,
    ) -> Device:
        """Register or update device FCM token for a user."""
        # Find if token already exists
        stmt = select(Device).where(Device.fcm_token == fcm_token)
        res = await self.db.execute(stmt)
        device = res.scalar_one_or_none()

        if device:
            # If exists but owned by someone else or inactive, update it
            device.user_id = user_id
            device.device_type = device_type
            device.device_info = device_info
            device.is_active = True
        else:
            device = Device(
                user_id=user_id,
                fcm_token=fcm_token,
                device_type=device_type,
                device_info=device_info,
                is_active=True,
            )
            self.db.add(device)

        await self.db.flush()
        await self.db.commit()
        return device

    async def unregister_device(self, user_id: uuid.UUID, fcm_token: str) -> bool:
        """Remove device FCM token."""
        stmt = select(Device).where(
            and_(Device.fcm_token == fcm_token, Device.user_id == user_id)
        )
        res = await self.db.execute(stmt)
        device = res.scalar_one_or_none()

        if device:
            await self.db.delete(device)
            await self.db.commit()
            return True
        return False

    async def rate_seller(
        self,
        seller_id: uuid.UUID,
        rater_id: uuid.UUID,
        rating_val: float,
        feedback: Optional[str] = None,
    ) -> dict:
        """Rate a seller/user and update their overall rating stats."""
        from app.modules.auth.models import SellerRating
        
        if seller_id == rater_id:
            raise BadRequestException("You cannot rate yourself")

        # Verify seller exists
        seller = await self.get_user_by_id(seller_id)
        if not seller:
            raise NotFoundException("Seller not found")

        # Check if already rated
        stmt = select(SellerRating).where(
            and_(
                SellerRating.seller_id == seller_id,
                SellerRating.rater_id == rater_id,
            )
        )
        res = await self.db.execute(stmt)
        existing_rating = res.scalar_one_or_none()

        if existing_rating:
            existing_rating.rating = rating_val
            existing_rating.feedback = feedback
        else:
            new_rating = SellerRating(
                seller_id=seller_id,
                rater_id=rater_id,
                rating=rating_val,
                feedback=feedback,
            )
            self.db.add(new_rating)
        
        await self.db.flush()

        # Recalculate average rating
        ratings_res = await self.db.execute(
            select(
                func.avg(SellerRating.rating),
                func.count(SellerRating.id)
            ).where(SellerRating.seller_id == seller_id)
        )
        avg_rating, count = ratings_res.first()

        seller.rating = float(avg_rating or 0.0)
        seller.reviews_count = int(count or 0)
        await self.db.flush()

        return {
            "seller_id": str(seller_id),
            "rating": seller.rating,
            "reviews_count": seller.reviews_count,
        }


