import uuid
from fastapi import APIRouter, Depends, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.users.schemas import UserResponse, UserUpdateRequest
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

@router.get(
    "/{user_id}/listings",
    summary="Get user listings",
    description="Retrieve all active listings created by a specific user.",
)
async def get_user_listings_endpoint(
    user_id: uuid.UUID,
    page: int = 1,
    page_size: int = 20,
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
