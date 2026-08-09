import logging
import uuid
from datetime import datetime, timezone
from typing import Optional, List
from sqlalchemy import select, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestException, NotFoundException, ForbiddenException
from app.modules.auth.models import User
from app.modules.listings.models import Listing, ListingImage
from app.modules.chat.models import Conversation, Message

logger = logging.getLogger(__name__)

class ChatService:
    """Service handling real-time chat conversations and messages."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_or_create_conversation(
        self,
        buyer_id: uuid.UUID,
        listing_id: Optional[uuid.UUID] = None,
        participant_id: Optional[uuid.UUID] = None,
    ) -> Conversation:
        """Get an existing conversation thread or create a new one."""
        seller_id = None

        if listing_id:
            stmt = select(Listing).where(Listing.id == listing_id)
            res = await self.db.execute(stmt)
            listing = res.scalar_one_or_none()
            if not listing:
                raise NotFoundException("E'lon topilmadi.")

            if listing.user_id == buyer_id:
                raise BadRequestException("O'z e'loningiz bo'yicha suhbat boshlay olmaysiz.")
            
            seller_id = listing.user_id
        elif participant_id:
            if participant_id == buyer_id:
                raise BadRequestException("O'zingiz bilan suhbat boshlay olmaysiz.")
            seller_id = participant_id
        else:
            raise BadRequestException("listing_id yoki participant_id ko'rsatilishi shart.")

        # Check if conversation already exists
        if listing_id:
            stmt = select(Conversation).where(
                and_(
                    Conversation.listing_id == listing_id,
                    Conversation.buyer_id == buyer_id,
                    Conversation.seller_id == seller_id
                )
            )
        else:
            stmt = select(Conversation).where(
                or_(
                    and_(Conversation.buyer_id == buyer_id, Conversation.seller_id == seller_id),
                    and_(Conversation.buyer_id == seller_id, Conversation.seller_id == buyer_id),
                )
            )

        res = await self.db.execute(stmt)
        conv = res.scalar_one_or_none()

        if not conv:
            conv = Conversation(
                listing_id=listing_id,
                buyer_id=buyer_id,
                seller_id=seller_id,
                is_blocked=False,
                last_message_at=datetime.now(timezone.utc)
            )
            self.db.add(conv)
            await self.db.flush()
            await self.db.refresh(conv)

        return conv

    async def get_user_conversations(self, user_id: uuid.UUID, page: int = 1, page_size: int = 20) -> dict:
        """Fetch active conversations list for a user, enriched with other user and listing info."""
        stmt = (
            select(Conversation)
            .where(
                or_(
                    Conversation.buyer_id == user_id,
                    Conversation.seller_id == user_id
                )
            )
            .order_by(Conversation.last_message_at.desc())
        )

        # Count total
        count_stmt = select(func.count()).select_from(stmt.subquery())
        count_res = await self.db.execute(count_stmt)
        total = count_res.scalar() or 0

        # Pagination
        offset = (page - 1) * page_size
        stmt = stmt.offset(offset).limit(page_size)
        res = await self.db.execute(stmt)
        conversations = res.scalars().all()

        serialized_conversations = []
        for c in conversations:
            # 1. Resolve other user info
            other_id = c.seller_id if c.buyer_id == user_id else c.buyer_id
            other_stmt = select(User).where(User.id == other_id)
            other_res = await self.db.execute(other_stmt)
            other_user = other_res.scalar_one_or_none()

            other_name = "Gloubex Foydalanuvchisi"
            other_avatar = None
            other_verified = False
            if other_user:
                other_name = f"{other_user.first_name or ''} {other_user.last_name or ''}".strip() or "Gloubex Foydalanuvchisi"
                other_avatar = other_user.avatar_url
                other_verified = (other_user.identity_status == "verified")

            # 2. Resolve listing summary info
            listing_title = None
            listing_price = None
            listing_currency = None
            listing_cover = None

            if c.listing_id:
                listing_stmt = select(Listing).where(Listing.id == c.listing_id)
                listing_res = await self.db.execute(listing_stmt)
                listing = listing_res.scalar_one_or_none()
                if listing:
                    listing_title = listing.title
                    listing_price = listing.price
                    listing_currency = listing.currency

                    # Get cover image
                    img_stmt = select(ListingImage).where(
                        and_(ListingImage.listing_id == c.listing_id, ListingImage.is_cover == True)
                    )
                    img_res = await self.db.execute(img_stmt)
                    img = img_res.scalar_one_or_none()
                    if img:
                        listing_cover = img.thumbnail_url or img.image_url

            serialized_conversations.append({
                "id": c.id,
                "listing_id": c.listing_id,
                "buyer_id": c.buyer_id,
                "seller_id": c.seller_id,
                "last_message_at": c.last_message_at,
                "is_blocked": c.is_blocked,
                "created_at": c.created_at,
                "other_user_id": other_id,
                "other_user_name": other_name,
                "other_user_avatar": other_avatar,
                "other_user_verified": other_verified,
                "listing_title": listing_title,
                "listing_price": listing_price,
                "listing_currency": listing_currency,
                "listing_cover_image": listing_cover
            })

        return {
            "items": serialized_conversations,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size,
        }

    async def get_conversation_messages(self, conversation_id: uuid.UUID, page: int = 1, page_size: int = 50) -> dict:
        """Get paginated message history for a conversation thread."""
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc())
        )

        # Count total
        count_stmt = select(func.count()).select_from(stmt.subquery())
        count_res = await self.db.execute(count_stmt)
        total = count_res.scalar() or 0

        # Pagination
        offset = (page - 1) * page_size
        stmt = stmt.offset(offset).limit(page_size)
        res = await self.db.execute(stmt)
        messages = res.scalars().all()

        return {
            "items": list(reversed(messages)),  # UI expects chronological order (oldest first)
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size,
        }

    async def create_message(
        self,
        conversation_id: uuid.UUID,
        sender_id: uuid.UUID,
        content: str,
        message_type: str = "text"
    ) -> Message:
        """Create a message record and update conversation thread's last activity."""
        # Check conversation thread exists
        stmt = select(Conversation).where(Conversation.id == conversation_id)
        res = await self.db.execute(stmt)
        conv = res.scalar_one_or_none()
        if not conv:
            raise NotFoundException("Suhbat topilmadi.")

        if conv.buyer_id != sender_id and conv.seller_id != sender_id:
            raise ForbiddenException("Siz bu suhbat a'zosi emassiz.")

        # Create message record
        msg = Message(
            conversation_id=conversation_id,
            sender_id=sender_id,
            content=content,
            message_type=message_type,
            status="sent"
        )
        self.db.add(msg)

        # Update conversation timestamp
        conv.last_message_at = datetime.now(timezone.utc)
        
        await self.db.flush()
        await self.db.refresh(msg)
        return msg

    async def delete_conversation(self, conversation_id: uuid.UUID, user_id: uuid.UUID):
        """Delete conversation thread (participants only)."""
        stmt = select(Conversation).where(Conversation.id == conversation_id)
        res = await self.db.execute(stmt)
        conv = res.scalar_one_or_none()
        if not conv:
            raise NotFoundException("Suhbat topilmadi.")
        if conv.buyer_id != user_id and conv.seller_id != user_id:
            raise ForbiddenException("Siz bu suhbat a'zosi emassiz.")
        
        await self.db.delete(conv)
        await self.db.flush()

    async def block_conversation(self, conversation_id: uuid.UUID, user_id: uuid.UUID) -> Conversation:
        """Block conversation thread (participants only)."""
        stmt = select(Conversation).where(Conversation.id == conversation_id)
        res = await self.db.execute(stmt)
        conv = res.scalar_one_or_none()
        if not conv:
            raise NotFoundException("Suhbat topilmadi.")
        if conv.buyer_id != user_id and conv.seller_id != user_id:
            raise ForbiddenException("Siz bu suhbat a'zosi emassiz.")
        
        conv.is_blocked = True
        await self.db.flush()
        await self.db.refresh(conv)
        return conv

    async def unblock_conversation(self, conversation_id: uuid.UUID, user_id: uuid.UUID) -> Conversation:
        """Unblock conversation thread (participants only)."""
        stmt = select(Conversation).where(Conversation.id == conversation_id)
        res = await self.db.execute(stmt)
        conv = res.scalar_one_or_none()
        if not conv:
            raise NotFoundException("Suhbat topilmadi.")
        if conv.buyer_id != user_id and conv.seller_id != user_id:
            raise ForbiddenException("Siz bu suhbat a'zosi emassiz.")
        
        conv.is_blocked = False
        await self.db.flush()
        await self.db.refresh(conv)
        return conv

    async def report_conversation(self, conversation_id: uuid.UUID, user_id: uuid.UUID, reason: str, description: Optional[str] = None):
        """Report conversation thread/user (participants only)."""
        stmt = select(Conversation).where(Conversation.id == conversation_id)
        res = await self.db.execute(stmt)
        conv = res.scalar_one_or_none()
        if not conv:
            raise NotFoundException("Suhbat topilmadi.")
        if conv.buyer_id != user_id and conv.seller_id != user_id:
            raise ForbiddenException("Siz bu suhbat a'zosi emassiz.")
        
        reported_user_id = conv.seller_id if conv.buyer_id == user_id else conv.buyer_id
        
        from app.modules.chat.models import Report
        report = Report(
            reporter_id=user_id,
            listing_id=conv.listing_id,
            reported_user_id=reported_user_id,
            reason=reason,
            description=description,
            status="pending"
        )
        self.db.add(report)
        await self.db.flush()
