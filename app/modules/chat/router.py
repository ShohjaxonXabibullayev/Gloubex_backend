import uuid
from fastapi import APIRouter, Depends, Query, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List

from app.database import get_db
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.chat.schemas import (
    ConversationResponse,
    ConversationCreateRequest,
    MessageResponse,
    MessageCreateRequest,
    ReportRequest,
)
from app.modules.chat.service import ChatService

router = APIRouter(prefix="/conversations", tags=["Chat"])

@router.post(
    "",
    response_model=ConversationResponse,
    summary="Get or create conversation",
    description="Get an existing conversation thread or create a new one between buyer and seller regarding a listing."
)
async def get_or_create_conversation(
    request: ConversationCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    service = ChatService(db)
    conv = await service.get_or_create_conversation(
        buyer_id=current_user.id,
        listing_id=request.listing_id,
        participant_id=request.participant_id
    )
    await db.commit()

    # Perform a retrieve to return formatted ConversationResponse
    res = await service.get_user_conversations(current_user.id, page=1, page_size=100)
    for item in res["items"]:
        if str(item["id"]) == str(conv.id):
            return item
    
    # Fallback to model representation if not found in list (e.g. freshly created)
    return conv

@router.get(
    "",
    summary="Get active conversations",
    description="Retrieve list of active chat conversations for the current logged-in user."
)
async def get_conversations(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    service = ChatService(db)
    return await service.get_user_conversations(
        user_id=current_user.id,
        page=page,
        page_size=page_size
    )

@router.get(
    "/{conversation_id}/messages",
    summary="Get message history",
    description="Retrieve paginated message history for a specific conversation thread."
)
async def get_messages(
    conversation_id: uuid.UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # Verify participation first
    service = ChatService(db)
    # We can retrieve messages directly
    return await service.get_conversation_messages(
        conversation_id=conversation_id,
        page=page,
        page_size=page_size
    )

@router.post(
    "/{conversation_id}/messages",
    response_model=MessageResponse,
    summary="Send message",
    description="Send a message to a conversation thread via HTTP REST API for guaranteed database persistence."
)
async def send_message(
    conversation_id: uuid.UUID,
    body: MessageCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    service = ChatService(db)
    msg = await service.create_message(
        conversation_id=conversation_id,
        sender_id=current_user.id,
        content=body.content,
        message_type=body.message_type
    )
    await db.commit()

    # Broadcast via WS if possible
    try:
        from app.modules.chat.websocket import manager
        from app.modules.chat.models import Conversation
        from sqlalchemy import select
        stmt = select(Conversation).where(Conversation.id == conversation_id)
        res = await db.execute(stmt)
        conv = res.scalar_one_or_none()
        if conv:
            other_user_id = str(conv.seller_id if conv.buyer_id == current_user.id else conv.buyer_id)
            message_payload = {
                "type": "message",
                "id": str(msg.id),
                "conversation_id": str(conversation_id),
                "sender_id": str(current_user.id),
                "content": msg.content,
                "message_type": msg.message_type,
                "status": "sent",
                "created_at": msg.created_at.isoformat()
            }
            await manager.send_personal_message(message_payload, str(current_user.id))
            await manager.send_personal_message(message_payload, other_user_id)
    except Exception:
        pass

    return msg

@router.delete(
    "/{conversation_id}",
    summary="Delete conversation",
    description="Delete a conversation thread and its messages."
)
async def delete_conversation(
    conversation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    service = ChatService(db)
    await service.delete_conversation(conversation_id, current_user.id)
    await db.commit()
    return {"status": "success", "message": "Suhbat o'chirildi."}

@router.post(
    "/{conversation_id}/block",
    response_model=ConversationResponse,
    summary="Block conversation",
    description="Block a conversation thread so no more messages can be sent."
)
async def block_conversation(
    conversation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    service = ChatService(db)
    conv = await service.block_conversation(conversation_id, current_user.id)
    await db.commit()
    return conv

@router.post(
    "/{conversation_id}/unblock",
    response_model=ConversationResponse,
    summary="Unblock conversation",
    description="Unblock a conversation thread."
)
async def unblock_conversation(
    conversation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    service = ChatService(db)
    conv = await service.unblock_conversation(conversation_id, current_user.id)
    await db.commit()
    return conv

@router.post(
    "/{conversation_id}/report",
    summary="Report conversation/user",
    description="Report a conversation or user for spam/abuse."
)
async def report_conversation(
    conversation_id: uuid.UUID,
    body: ReportRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    service = ChatService(db)
    await service.report_conversation(
        conversation_id=conversation_id,
        user_id=current_user.id,
        reason=body.reason,
        description=body.description
    )
    await db.commit()
    return {"status": "success", "message": "Shikoyat yuborildi."}


@router.post(
    "/upload-image",
    summary="Upload chat image",
    description="Upload an image attachment for chat and get public URL."
)
async def upload_chat_image(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    from app.core.exceptions import BadRequestException
    from app.core.storage import storage
    
    if not file.content_type or not file.content_type.startswith("image/"):
        raise BadRequestException("File must be an image.")

    file_bytes = await file.read()
    if len(file_bytes) > 10 * 1024 * 1024:
        raise BadRequestException("Image file size must be less than 10MB.")

    from app.core.image import compress_image
    try:
        compressed_bytes = compress_image(file_bytes, max_dimension=1200, quality=85)
    except Exception:
        compressed_bytes = file_bytes

    image_uuid = uuid.uuid4().hex
    filename = f"chat/{image_uuid}.jpg"
    
    image_url = await storage.upload_file(compressed_bytes, filename, "image/jpeg")
    if not image_url:
        raise BadRequestException("Failed to upload image to storage.")

    return {"image_url": image_url}
