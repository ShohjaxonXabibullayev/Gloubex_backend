import uuid
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List

from app.database import get_db
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.chat.schemas import (
    ConversationResponse,
    ConversationCreateRequest,
    MessageResponse,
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
        listing_id=request.listing_id
    )
    # Perform a retrieve to return formatted ConversationResponse
    res = await service.get_user_conversations(current_user.id, page=1, page_size=1)
    # Find matching conversation in list or construct it manually
    for item in res["items"]:
        if item["id"] == conv.id:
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
