"""Notifications API router — bildirishnomalar endpointlari."""
import uuid
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.notifications.service import NotificationService
from app.core.exceptions import NotFoundException

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get(
    "",
    summary="Bildirishnomalar ro'yxati",
    description="Foydalanuvchi bildirishnomalarini paginated ko'rinishda olish.",
)
async def get_notifications(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = NotificationService(db)
    return await service.get_user_notifications(
        user_id=current_user.id,
        page=page,
        page_size=page_size,
    )


@router.patch(
    "/{notification_id}/read",
    summary="Bildirishnomani o'qildi deb belgilash",
)
async def mark_notification_read(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = NotificationService(db)
    success = await service.mark_read(
        notification_id=notification_id,
        user_id=current_user.id,
    )
    if not success:
        raise NotFoundException("Bildirishnoma topilmadi.")
    return {"success": True, "message": "O'qildi deb belgilandi."}


@router.patch(
    "/read-all",
    summary="Barcha bildirishnomalarni o'qildi deb belgilash",
)
async def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = NotificationService(db)
    count = await service.mark_all_read(user_id=current_user.id)
    return {
        "success": True,
        "message": f"{count} ta bildirishnoma o'qildi deb belgilandi.",
        "updated_count": count,
    }
