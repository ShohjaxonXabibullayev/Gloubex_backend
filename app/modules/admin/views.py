import uuid
from typing import Any

from sqladmin import ModelView
from sqladmin.authentication import AuthenticationBackend
from fastapi import Request
from sqlalchemy import select

from app.database import async_session
from app.modules.auth.models import User, OTPCode, Follower
from app.modules.categories.models import Category
from app.modules.listings.models import Listing, ListingImage, Favorite
from app.modules.orders.models import Order, Transaction, Escrow, SellerWallet, Withdrawal, WalletTransaction
from app.modules.chat.models import Conversation, Message, Report
from app.modules.notifications.models import Notification
from app.core.security import verify_password
from app.config import settings


class AdminActionBlocked(Exception):
    """Abort an admin action and show ``message`` to the operator.

    SQLAdmin's delete button drops the raw HTTP response body straight into a
    browser ``alert()``. A normal ``HTTPException`` would render the full
    error.html page, so the alert would show HTML source. main.py registers a
    plain-text handler for this exception instead, so the operator sees just
    the message.
    """

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class AdminAuth(AuthenticationBackend):
    async def login(self, request: Request) -> bool:
        form = await request.form()
        phone = form.get("username")
        password = form.get("password")
        
        if not phone or not password:
            return False

        # Normalize phone number
        digits_only = "".join(filter(str.isdigit, phone))
        if len(digits_only) == 9:
            phone = f"+998{digits_only}"
        elif digits_only.startswith("998") and len(digits_only) == 12:
            phone = f"+{digits_only}"

        async with async_session() as db:
            result = await db.execute(select(User).where(User.phone == phone))
            user = result.scalar_one_or_none()
            
            if not user or not user.hashed_password:
                return False
            
            if not verify_password(password, user.hashed_password):
                return False
            
            if user.role not in ("admin", "super_admin") or not user.is_active:
                return False

            request.session.update({"token": str(user.id)})
            return True

    async def logout(self, request: Request) -> bool:
        request.session.clear()
        return True

    async def authenticate(self, request: Request) -> bool:
        user_id = request.session.get("token")
        if not user_id:
            return False

        async with async_session() as db:
            try:
                user_uuid = uuid.UUID(user_id)
            except ValueError:
                return False
                
            result = await db.execute(select(User).where(User.id == user_uuid))
            user = result.scalar_one_or_none()
            
            if not user or user.role not in ("admin", "super_admin") or not user.is_active:
                return False
                
            return True


# Authentication Instance
admin_auth = AdminAuth(secret_key=settings.SECRET_KEY)


class UserAdmin(ModelView, model=User):
    column_list = [
        User.id,
        User.phone,
        User.first_name,
        User.last_name,
        User.email,
        User.role,
        User.is_active,
        User.is_verified,
        User.identity_status,
        User.created_at,
    ]
    column_searchable_list = [User.phone, User.first_name, User.last_name, User.email]
    column_filters = [User.role, User.is_active, User.is_verified, User.identity_status]
    column_default_sort = [(User.created_at, True)]
    name = "Foydalanuvchi"
    name_plural = "Foydalanuvchilar"
    icon = "fa-solid fa-users"

    async def delete_model(self, request: Request, pk: Any) -> None:
        """Delete a user through the same cascade-safe path as in-app deletion.

        SQLAdmin's default deletes a row with ``session.delete(user)``. The
        ``User`` relationships (listings, devices, seller_wallet) have NOT NULL
        foreign keys and no ORM-side delete cascade, so SQLAlchemy first tries
        to NULL those children out before removing the user — the database
        rejects that, which surfaces as an "Internal Server Error" in the panel
        (and it fires for both single and bulk deletes: the route calls this
        method once per selected id).

        We reuse ``UserService.delete_account`` instead. It removes every
        dependent row explicitly, deepest child first, and never relies on the
        live FK constraints matching the models — so an admin deleting a user
        behaves exactly like that user deleting their own account.

        Two accounts are protected from deletion here: the admin who is signed
        in (deleting yourself mid-session) and any ``super_admin`` (a safety net
        against wiping the top-level operator by accident, e.g. in a bulk
        select). Both raise ``AdminActionBlocked`` so the panel shows a clear
        message instead of silently doing nothing.
        """
        # Imported here, not at module load, to match the lazy-import pattern
        # the rest of this cascade code uses and avoid any import cycle.
        from app.modules.users.service import UserService

        user_id = uuid.UUID(str(pk))

        # The auth backend stores the signed-in admin's id as the session token.
        current_admin_id = request.session.get("token")
        if current_admin_id and str(current_admin_id) == str(user_id):
            raise AdminActionBlocked(
                "O'z akkauntingizni bu yerdan o'chira olmaysiz."
            )

        async with async_session() as session:
            user = await session.get(User, user_id)
            if user is None:
                return
            if user.role == "super_admin":
                raise AdminActionBlocked(
                    "Super admin akkauntini o'chirib bo'lmaydi."
                )
            await UserService(session).delete_account(user)
            await session.commit()


class ListingAdmin(ModelView, model=Listing):
    column_list = [
        Listing.id,
        Listing.title,
        Listing.price,
        Listing.currency,
        Listing.status,
        Listing.region,
        Listing.city,
        Listing.created_at,
    ]
    column_searchable_list = [Listing.title, Listing.description]
    column_filters = [Listing.status, Listing.currency, Listing.condition]
    column_default_sort = [(Listing.created_at, True)]
    name = "E'lon"
    name_plural = "E'lonlar"
    icon = "fa-solid fa-rectangle-list"


class CategoryAdmin(ModelView, model=Category):
    column_list = [Category.id, Category.name_uz, Category.name_ru, Category.slug]
    column_searchable_list = [Category.name_uz, Category.name_ru, Category.slug]
    name = "Kategoriya"
    name_plural = "Kategoriyalar"
    icon = "fa-solid fa-tags"


class OrderAdmin(ModelView, model=Order):
    column_list = [
        Order.id,
        Order.buyer_id,
        Order.seller_id,
        Order.listing_id,
        Order.amount,
        Order.status,
        Order.created_at,
    ]
    column_filters = [Order.status]
    name = "Buyurtma"
    name_plural = "Buyurtmalar"
    icon = "fa-solid fa-cart-shopping"


class TransactionAdmin(ModelView, model=Transaction):
    column_list = [
        Transaction.id,
        Transaction.order_id,
        Transaction.amount,
        Transaction.provider,
        Transaction.status,
        Transaction.created_at,
    ]
    column_filters = [Transaction.status, Transaction.provider]
    name = "Tranzaksiya"
    name_plural = "Tranzaksiyalar"
    icon = "fa-solid fa-credit-card"


class EscrowAdmin(ModelView, model=Escrow):
    column_list = [
        Escrow.id,
        Escrow.order_id,
        Escrow.amount,
        Escrow.status,
        Escrow.created_at,
    ]
    column_filters = [Escrow.status]
    name = "Escrow"
    name_plural = "Escrow Saqlovlar"
    icon = "fa-solid fa-vault"


class MessageAdmin(ModelView, model=Message):
    column_list = [
        Message.id,
        Message.sender_id,
        Message.conversation_id,
        Message.message_type,
        Message.status,
        Message.created_at,
    ]
    column_filters = [Message.message_type, Message.status]
    column_searchable_list = [Message.content]
    name = "Xabar"
    name_plural = "Xabarlar"
    icon = "fa-solid fa-comment"


class NotificationAdmin(ModelView, model=Notification):
    column_list = [
        Notification.id,
        Notification.user_id,
        Notification.title,
        Notification.is_read,
        Notification.created_at,
    ]
    column_filters = [Notification.is_read]
    name = "Bildirishnoma"
    name_plural = "Bildirishnomalar"
    icon = "fa-solid fa-bell"


class ReportAdmin(ModelView, model=Report):
    column_list = [
        Report.id,
        Report.reporter_id,
        Report.reported_user_id,
        Report.listing_id,
        Report.reason,
        Report.status,
        Report.created_at,
    ]
    column_filters = [Report.status]
    name = "Shikoyat"
    name_plural = "Shikoyatlar"
    icon = "fa-solid fa-triangle-exclamation"


# List of all views to register
admin_views = [
    UserAdmin,
    ListingAdmin,
    CategoryAdmin,
    OrderAdmin,
    TransactionAdmin,
    EscrowAdmin,
    MessageAdmin,
    NotificationAdmin,
    ReportAdmin,
]
