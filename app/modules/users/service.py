import logging
import uuid
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.modules.auth.models import User
from app.modules.users.schemas import UserUpdateRequest
from app.core.image import compress_image
from app.core.storage import storage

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
