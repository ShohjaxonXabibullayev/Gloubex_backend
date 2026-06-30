import uuid
from datetime import datetime
from typing import Optional, Any
from pydantic import BaseModel, Field

class WalletResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    balance: float
    total_earned: float
    total_withdrawn: float
    total_commission: float
    updated_at: datetime

    class Config:
        from_attributes = True

class WalletTransactionResponse(BaseModel):
    id: uuid.UUID
    wallet_id: uuid.UUID
    type: str  # deposit, promotion_purchase
    amount: float
    currency: str
    status: str  # pending, completed, failed, cancelled
    provider: Optional[str] = None
    provider_transaction_id: Optional[str] = None
    metadata: Optional[Any] = None
    created_at: datetime

    class Config:
        from_attributes = True

class WalletTopupRequest(BaseModel):
    amount: float = Field(..., gt=0, description="Top-up amount in UZS")

class WalletTopupResponse(BaseModel):
    transaction_id: uuid.UUID
    payme_url: str
    amount: float

class PromoteListingRequest(BaseModel):
    plan_id: str = Field(..., description="Promotion plan ID (3_days, 7_days, 15_days, 30_days)")
