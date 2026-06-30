import uuid
from fastapi import APIRouter, Depends, Query, Request, Header
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional

from app.database import get_db
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.orders.schemas import (
    WalletResponse,
    WalletTransactionResponse,
    WalletTopupRequest,
    WalletTopupResponse,
    PromoteListingRequest,
)
from app.modules.orders.service import OrderService
from app.modules.listings.schemas import ListingResponse

router = APIRouter(tags=["Wallet & Payments"])

@router.get(
    "/wallet",
    response_model=WalletResponse,
    summary="Get user wallet balance",
    description="Retrieve the current wallet balance and details of the logged in user."
)
async def get_wallet(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    service = OrderService(db)
    wallet = await service.get_or_create_wallet(current_user.id)
    return wallet

@router.get(
    "/wallet/transactions",
    summary="Get transaction history",
    description="Get paginated transaction list for the current user's wallet."
)
async def get_transactions(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    service = OrderService(db)
    wallet = await service.get_or_create_wallet(current_user.id)
    return await service.get_wallet_transactions(wallet.id, page, page_size)

@router.post(
    "/wallet/topup",
    response_model=WalletTopupResponse,
    summary="Initiate wallet topup",
    description="Initiate a topup transaction and retrieve the Payme checkout URL."
)
async def initiate_topup(
    request: WalletTopupRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    service = OrderService(db)
    return await service.initiate_topup(current_user, request.amount)

@router.post(
    "/listings/{listing_id}/promote",
    response_model=ListingResponse,
    summary="Promote listing",
    description="Purchase promotion/reklama plan for the specified listing using wallet balance."
)
async def promote_listing(
    listing_id: uuid.UUID,
    request: PromoteListingRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    service = OrderService(db)
    listing = await service.promote_listing(
        user_id=current_user.id,
        listing_id=listing_id,
        plan_id=request.plan_id
    )
    return listing

@router.post(
    "/payments/payme/callback",
    summary="Payme Webhook Callback",
    description="Exposes endpoint for Payme JSON-RPC 2.0 Webhook integration."
)
async def payme_callback(
    request: Request,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    payload = await request.json()
    service = OrderService(db)
    return await service.handle_payme_callback(payload, authorization)
