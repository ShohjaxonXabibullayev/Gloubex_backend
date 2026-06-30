"""Firebase Cloud Messaging (FCM) service for push notifications."""
import logging
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

logger = logging.getLogger(__name__)


class FCMService:
    """Firebase Cloud Messaging service.
    
    firebase-admin SDK ishlatadi. Agar FIREBASE_CREDENTIALS_PATH
    sozlanmagan bo'lsa, xatolar log qilinadi (silent fail).
    """

    _initialized = False
    _app = None

    @classmethod
    def _init_app(cls):
        """Initialize Firebase app lazily."""
        if cls._initialized:
            return cls._app is not None

        cls._initialized = True
        try:
            from app.config import settings
            import firebase_admin
            from firebase_admin import credentials

            if not settings.FIREBASE_CREDENTIALS_PATH:
                logger.warning(
                    "FCM: FIREBASE_CREDENTIALS_PATH not set. "
                    "Push notifications are disabled."
                )
                return False

            cred = credentials.Certificate(settings.FIREBASE_CREDENTIALS_PATH)
            cls._app = firebase_admin.initialize_app(cred)
            logger.info("FCM: Firebase Admin SDK initialized.")
            return True
        except ImportError:
            logger.warning(
                "FCM: firebase-admin not installed. "
                "Run: pip install firebase-admin"
            )
            return False
        except Exception as e:
            logger.error(f"FCM: Failed to initialize Firebase: {e}")
            return False

    async def send_push(
        self,
        *,
        fcm_token: str,
        title: str,
        body: str,
        data: Optional[dict] = None,
    ) -> bool:
        """Send push notification to a single device token."""
        if not self._init_app():
            return False

        try:
            from firebase_admin import messaging

            message = messaging.Message(
                notification=messaging.Notification(title=title, body=body),
                data={k: str(v) for k, v in (data or {}).items()},
                token=fcm_token,
                android=messaging.AndroidConfig(
                    priority="high",
                    notification=messaging.AndroidNotification(
                        sound="default",
                        click_action="FLUTTER_NOTIFICATION_CLICK",
                    ),
                ),
                apns=messaging.APNSConfig(
                    payload=messaging.APNSPayload(
                        aps=messaging.Aps(sound="default", badge=1)
                    )
                ),
            )
            messaging.send(message)
            logger.debug(f"FCM: Push sent to token {fcm_token[:20]}...")
            return True
        except Exception as e:
            logger.warning(f"FCM: Failed to send push: {e}")
            return False

    async def send_to_user(
        self,
        *,
        db: AsyncSession,
        user_id,
        title: str,
        body: str,
        data: Optional[dict] = None,
    ) -> int:
        """Send push notification to all active devices of a user.
        
        Returns count of successfully sent notifications.
        """
        from app.modules.auth.models import Device

        result = await db.execute(
            select(Device).where(
                Device.user_id == user_id,
                Device.is_active == True,
            )
        )
        devices = result.scalars().all()

        if not devices:
            logger.debug(f"FCM: No active devices for user {user_id}")
            return 0

        sent = 0
        for device in devices:
            success = await self.send_push(
                fcm_token=device.fcm_token,
                title=title,
                body=body,
                data=data,
            )
            if success:
                sent += 1

        return sent

    async def send_to_users(
        self,
        *,
        db: AsyncSession,
        user_ids: list,
        title: str,
        body: str,
        data: Optional[dict] = None,
    ) -> int:
        """Send push to multiple users (e.g., followers)."""
        total = 0
        for user_id in user_ids:
            total += await self.send_to_user(
                db=db,
                user_id=user_id,
                title=title,
                body=body,
                data=data,
            )
        return total


# Singleton instance
fcm_service = FCMService()
