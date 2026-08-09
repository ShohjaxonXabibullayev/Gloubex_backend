import uuid
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field

class MessageResponse(BaseModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    sender_id: uuid.UUID
    content: str
    message_type: str = "text"
    status: str = "sent"
    created_at: datetime

    class Config:
        from_attributes = True

class ConversationResponse(BaseModel):
    id: uuid.UUID
    listing_id: Optional[uuid.UUID] = None
    buyer_id: uuid.UUID
    seller_id: uuid.UUID
    last_message_at: Optional[datetime] = None
    is_blocked: bool = False
    created_at: datetime
    
    # Custom fields for UI convenience
    other_user_id: Optional[uuid.UUID] = None
    other_user_name: Optional[str] = None
    other_user_avatar: Optional[str] = None
    other_user_verified: bool = False
    
    listing_title: Optional[str] = None
    listing_price: Optional[float] = None
    listing_currency: Optional[str] = None
    listing_cover_image: Optional[str] = None

    class Config:
        from_attributes = True

class ConversationCreateRequest(BaseModel):
    listing_id: Optional[uuid.UUID] = None
    participant_id: Optional[uuid.UUID] = None

class MessageCreateRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=5000)
    message_type: str = "text"

class ReportRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    message_type: str = "text"
