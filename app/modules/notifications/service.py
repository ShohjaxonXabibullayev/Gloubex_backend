"""Notification service — DB saqlash va FCM push yuborish."""
import logging
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, func

from app.modules.notifications.models import Notification
from app.core.fcm import fcm_service

logger = logging.getLogger(__name__)


class NotificationService:

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(
        self,
        *,
        user_id,
        notification_type: str,
        title: str,
        body: str = "",
        data: Optional[dict] = None,
        send_push: bool = True,
    ) -> Notification:
        """Create in-app notification and optionally send FCM push."""
        notif = Notification(
            user_id=user_id,
            type=notification_type,
            title=title,
            body=body,
            data=data or {},
        )
        self.db.add(notif)
        await self.db.commit()
        await self.db.refresh(notif)

        # FCM push yuborish
        if send_push:
            await fcm_service.send_to_user(
                db=self.db,
                user_id=user_id,
                title=title,
                body=body,
                data=data,
            )

        return notif

    async def get_user_notifications(
        self,
        user_id,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        """Foydalanuvchi bildirishnomalarini paginated ko'rinishda olish."""
        offset = (page - 1) * page_size

        # Jami soni
        count_result = await self.db.execute(
            select(func.count()).select_from(Notification).where(
                Notification.user_id == user_id
            )
        )
        total = count_result.scalar() or 0

        # O'qilmagan soni
        unread_result = await self.db.execute(
            select(func.count()).select_from(Notification).where(
                Notification.user_id == user_id,
                Notification.is_read == False,
            )
        )
        unread_count = unread_result.scalar() or 0

        # Bildirishnomalar ro'yxati
        result = await self.db.execute(
            select(Notification)
            .where(Notification.user_id == user_id)
            .order_by(Notification.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        notifications = result.scalars().all()

        return {
            "total": total,
            "unread_count": unread_count,
            "page": page,
            "page_size": page_size,
            "items": [self._serialize(n) for n in notifications],
        }

    async def mark_read(self, notification_id, user_id) -> bool:
        """Bitta bildirishnomani o'qildi deb belgilash."""
        result = await self.db.execute(
            select(Notification).where(
                Notification.id == notification_id,
                Notification.user_id == user_id,
            )
        )
        notif = result.scalar_one_or_none()
        if not notif:
            return False
        notif.is_read = True
        await self.db.commit()
        return True

    async def mark_all_read(self, user_id) -> int:
        """Barcha bildirishnomalarni o'qildi deb belgilash."""
        result = await self.db.execute(
            update(Notification)
            .where(
                Notification.user_id == user_id,
                Notification.is_read == False,
            )
            .values(is_read=True)
            .returning(Notification.id)
        )
        await self.db.commit()
        return len(result.fetchall())

    def _serialize(self, n: Notification) -> dict:
        return {
            "id": str(n.id),
            "type": n.type,
            "title": n.title,
            "body": n.body,
            "data": n.data or {},
            "is_read": n.is_read,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        }
