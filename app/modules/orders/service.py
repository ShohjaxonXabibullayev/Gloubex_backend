import base64
import logging
import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional, Any
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import BadRequestException, NotFoundException, ForbiddenException
from app.modules.auth.models import User
from app.modules.listings.models import Listing
from app.modules.orders.models import SellerWallet, WalletTransaction

logger = logging.getLogger(__name__)

class OrderService:
    """Service handling Wallet, Transactions, Promotions, and Payments (OLX Model)."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_or_create_wallet(self, user_id: uuid.UUID) -> SellerWallet:
        """Fetch or create user's seller/promoter wallet."""
        stmt = select(SellerWallet).where(SellerWallet.user_id == user_id)
        res = await self.db.execute(stmt)
        wallet = res.scalar_one_or_none()
        if not wallet:
            wallet = SellerWallet(user_id=user_id, balance=0.0)
            self.db.add(wallet)
            await self.db.flush()
            await self.db.refresh(wallet)
        return wallet

    async def get_wallet_transactions(self, wallet_id: uuid.UUID, page: int = 1, page_size: int = 20) -> dict:
        """Fetch paginated transaction logs for a wallet."""
        stmt = (
            select(WalletTransaction)
            .where(WalletTransaction.wallet_id == wallet_id)
            .order_by(WalletTransaction.created_at.desc())
        )
        count_stmt = select(func.count()).select_from(stmt.subquery())
        count_res = await self.db.execute(count_stmt)
        total = count_res.scalar() or 0

        offset = (page - 1) * page_size
        stmt = stmt.offset(offset).limit(page_size)
        res = await self.db.execute(stmt)
        items = res.scalars().all()

        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size,
        }

    async def initiate_topup(self, user: User, amount: float) -> dict:
        """Create a pending transaction and generate base64 encoded Payme checkout URL."""
        if amount <= 1000:
            raise BadRequestException("Minimal to'ldirish summasi 1000 UZS bo'lishi kerak.")

        wallet = await self.get_or_create_wallet(user.id)
        
        # Create a pending transaction record
        tx = WalletTransaction(
            wallet_id=wallet.id,
            type="deposit",
            amount=amount,
            currency="UZS",
            status="pending",
            provider="payme"
        )
        self.db.add(tx)
        await self.db.flush()
        await self.db.refresh(tx)

        # Generate Payme checkout URL using Merchant ID, user ID, amount in tiyins (UZS * 100)
        # Format required by Payme: m=<merchant_id>;ac.user_id=<user_id>;a=<amount_tiyin>
        amount_tiyin = int(amount * 100)
        merchant_id = settings.PAYME_MERCHANT_ID or "64a06511b058a9e46950a417"  # Default test ID if not provided
        params_str = f"m={merchant_id};ac.user_id={user.id};a={amount_tiyin}"
        encoded_params = base64.b64encode(params_str.encode("utf-8")).decode("utf-8")
        payme_url = f"https://checkout.paycom.uz/{encoded_params}"

        return {
            "transaction_id": tx.id,
            "payme_url": payme_url,
            "amount": amount
        }

    async def promote_listing(self, user_id: uuid.UUID, listing_id: uuid.UUID, plan_id: str) -> Listing:
        """Deduct wallet balance and boost the listing's target/promotion date."""
        # Fetch listing
        stmt = select(Listing).where(Listing.id == listing_id)
        res = await self.db.execute(stmt)
        listing = res.scalar_one_or_none()
        if not listing:
            raise NotFoundException("E'lon topilmadi.")
        if listing.user_id != user_id:
            raise ForbiddenException("Siz faqat o'z e'loningizni reklama qila olasiz.")

        # Map plan to duration and price
        plans = {
            "3_days": {"cost": 10000.0, "days": 3},
            "7_days": {"cost": 20000.0, "days": 7},
            "15_days": {"cost": 35000.0, "days": 15},
            "30_days": {"cost": 60000.0, "days": 30},
        }
        if plan_id not in plans:
            raise BadRequestException("Noto'g'ri reklama rejasi tanlandi.")

        plan = plans[plan_id]
        cost = plan["cost"]
        days = plan["days"]

        # Deduct wallet balance
        wallet = await self.get_or_create_wallet(user_id)
        if wallet.balance < cost:
            raise BadRequestException("Hisobingizda mablag' yetarli emas. Hamyonni to'ldiring.")

        wallet.balance -= cost

        # Save transaction log
        tx = WalletTransaction(
            wallet_id=wallet.id,
            type="promotion_purchase",
            amount=cost,
            currency="UZS",
            status="completed",
            provider="manual",
            metadata={"plan_id": plan_id, "days": days, "listing_id": str(listing_id)}
        )
        self.db.add(tx)

        # Update promoted_until
        current_time = datetime.now(timezone.utc)
        # Adjust listing.promoted_until to possess timezone-awareness if it lacks one (to compare with current_time)
        promoted_until_tz = listing.promoted_until
        if promoted_until_tz and promoted_until_tz.tzinfo is None:
            promoted_until_tz = promoted_until_tz.replace(tzinfo=timezone.utc)

        if promoted_until_tz and promoted_until_tz > current_time:
            listing.promoted_until = promoted_until_tz + timedelta(days=days)
        else:
            listing.promoted_until = current_time + timedelta(days=days)

        await self.db.flush()
        await self.db.refresh(listing)

        # Re-index listing in Meilisearch
        try:
            from app.core.search import search_service
            await search_service.index_listing(listing)
        except Exception as e:
            logger.warning(f"Failed to re-index listing {listing.id} after promotion: {e}")

        return listing

    # --- Payme JSON-RPC 2.0 Webhook Callback ---

    def check_payme_auth(self, authorization_header: Optional[str]) -> bool:
        """Authenticate Payme Basic Authentication header."""
        if not authorization_header or not authorization_header.startswith("Basic "):
            return False
        try:
            encoded = authorization_header.split(" ")[1]
            decoded = base64.b64decode(encoded).decode("utf-8")
            parts = decoded.split(":")
            if len(parts) == 2 and parts[0] == "paycom":
                secret_key = settings.PAYME_SECRET_KEY or "d1234_your_secret_key_here"
                if parts[1] == secret_key:
                    return True
        except Exception:
            pass
        return False

    def json_rpc_error(self, code: int, message: str, id_val: Any = None) -> dict:
        return {
            "jsonrpc": "2.0",
            "error": {
                "code": code,
                "message": message
            },
            "id": id_val
        }

    def json_rpc_result(self, result: Any, id_val: Any = None) -> dict:
        return {
            "jsonrpc": "2.0",
            "result": result,
            "id": id_val
        }

    async def handle_payme_callback(self, payload: dict, auth_header: Optional[str]) -> dict:
        """Process Payme JSON-RPC webhook callback requests."""
        # 1. Authenticate Request
        if not self.check_payme_auth(auth_header):
            return self.json_rpc_error(-32504, "Insufficient privilege")

        method = payload.get("method")
        params = payload.get("params", {})
        id_val = payload.get("id")

        if not method:
            return self.json_rpc_error(-32600, "Invalid Request", id_val)

        try:
            if method == "CheckPerformTransaction":
                return await self._payme_check_perform_transaction(params, id_val)
            elif method == "CreateTransaction":
                return await self._payme_create_transaction(params, id_val)
            elif method == "PerformTransaction":
                return await self._payme_perform_transaction(params, id_val)
            elif method == "CancelTransaction":
                return await self._payme_cancel_transaction(params, id_val)
            elif method == "CheckTransaction":
                return await self._payme_check_transaction(params, id_val)
            else:
                return self.json_rpc_error(-32601, "Method not found", id_val)
        except Exception as e:
            logger.error(f"Error handling Payme method {method}: {e}", exc_info=True)
            return self.json_rpc_error(-31099, "System error", id_val)

    async def _payme_check_perform_transaction(self, params: dict, id_val: Any) -> dict:
        user_id_str = params.get("account", {}).get("user_id")
        if not user_id_str:
            return self.json_rpc_error(-32602, "Invalid parameters", id_val)
        try:
            user_id = uuid.UUID(user_id_str)
        except ValueError:
            return self.json_rpc_error(-31050, "User not found", id_val)

        stmt = select(User).where(User.id == user_id)
        user_res = await self.db.execute(stmt)
        user = user_res.scalar_one_or_none()
        if not user:
            return self.json_rpc_error(-31050, "User not found", id_val)

        amount_tiyin = params.get("amount")
        if not amount_tiyin or amount_tiyin < 100000:  # Min 1000 UZS (100000 tiyin)
            return self.json_rpc_error(-31051, "Invalid amount", id_val)

        return self.json_rpc_result({"allow": True}, id_val)

    async def _payme_create_transaction(self, params: dict, id_val: Any) -> dict:
        payme_tx_id = params.get("id")
        if not payme_tx_id:
            return self.json_rpc_error(-32602, "Invalid transaction ID", id_val)

        # Check if transaction already exists
        stmt = select(WalletTransaction).where(WalletTransaction.provider_transaction_id == payme_tx_id)
        res = await self.db.execute(stmt)
        existing_tx = res.scalar_one_or_none()

        if existing_tx:
            if existing_tx.status == "pending":
                create_time = int(existing_tx.created_at.timestamp() * 1000)
                return self.json_rpc_result({
                    "create_time": create_time,
                    "transaction": str(existing_tx.id),
                    "state": 1
                }, id_val)
            else:
                return self.json_rpc_error(-31008, "Transaction state is invalid", id_val)

        # Validate account and amount
        user_id_str = params.get("account", {}).get("user_id")
        if not user_id_str:
            return self.json_rpc_error(-32602, "Invalid parameters", id_val)
        try:
            user_id = uuid.UUID(user_id_str)
        except ValueError:
            return self.json_rpc_error(-31050, "User not found", id_val)

        stmt = select(User).where(User.id == user_id)
        user_res = await self.db.execute(stmt)
        user = user_res.scalar_one_or_none()
        if not user:
            return self.json_rpc_error(-31050, "User not found", id_val)

        amount_tiyin = params.get("amount")
        if not amount_tiyin or amount_tiyin < 100000:
            return self.json_rpc_error(-31051, "Invalid amount", id_val)

        # Create new pending transaction
        wallet = await self.get_or_create_wallet(user_id)
        new_tx = WalletTransaction(
            wallet_id=wallet.id,
            type="deposit",
            amount=amount_tiyin / 100.0,
            currency="UZS",
            status="pending",
            provider="payme",
            provider_transaction_id=payme_tx_id,
            metadata={"payme_time": params.get("time")}
        )
        self.db.add(new_tx)
        await self.db.flush()

        create_time = int(new_tx.created_at.timestamp() * 1000)
        return self.json_rpc_result({
            "create_time": create_time,
            "transaction": str(new_tx.id),
            "state": 1
        }, id_val)

    async def _payme_perform_transaction(self, params: dict, id_val: Any) -> dict:
        payme_tx_id = params.get("id")
        stmt = select(WalletTransaction).where(WalletTransaction.provider_transaction_id == payme_tx_id)
        res = await self.db.execute(stmt)
        tx = res.scalar_one_or_none()

        if not tx:
            return self.json_rpc_error(-31001, "Transaction not found", id_val)

        if tx.status == "pending":
            # Mark transaction completed and top up wallet
            tx.status = "completed"
            
            wallet_stmt = select(SellerWallet).where(SellerWallet.id == tx.wallet_id)
            wallet_res = await self.db.execute(wallet_stmt)
            wallet = wallet_res.scalar_one()
            wallet.balance += tx.amount

            perform_time = int(datetime.now(timezone.utc).timestamp() * 1000)
            tx.metadata = {**(tx.metadata or {}), "perform_time": perform_time}
            await self.db.flush()

            return self.json_rpc_result({
                "transaction": str(tx.id),
                "perform_time": perform_time,
                "state": 2
            }, id_val)

        elif tx.status == "completed":
            perform_time = tx.metadata.get("perform_time") if tx.metadata else int(tx.created_at.timestamp() * 1000)
            return self.json_rpc_result({
                "transaction": str(tx.id),
                "perform_time": perform_time,
                "state": 2
            }, id_val)
        else:
            return self.json_rpc_error(-31008, "Transaction state is invalid", id_val)

    async def _payme_cancel_transaction(self, params: dict, id_val: Any) -> dict:
        payme_tx_id = params.get("id")
        stmt = select(WalletTransaction).where(WalletTransaction.provider_transaction_id == payme_tx_id)
        res = await self.db.execute(stmt)
        tx = res.scalar_one_or_none()

        if not tx:
            return self.json_rpc_error(-31001, "Transaction not found", id_val)

        reason = params.get("reason", 1)

        if tx.status == "pending":
            tx.status = "cancelled"
            cancel_time = int(datetime.now(timezone.utc).timestamp() * 1000)
            tx.metadata = {**(tx.metadata or {}), "cancel_time": cancel_time, "cancel_reason": reason}
            await self.db.flush()

            return self.json_rpc_result({
                "transaction": str(tx.id),
                "cancel_time": cancel_time,
                "state": -1
            }, id_val)

        elif tx.status == "completed":
            # Deduct balance from wallet (refund process)
            wallet_stmt = select(SellerWallet).where(SellerWallet.id == tx.wallet_id)
            wallet_res = await self.db.execute(wallet_stmt)
            wallet = wallet_res.scalar_one()
            
            wallet.balance -= tx.amount
            tx.status = "cancelled"
            cancel_time = int(datetime.now(timezone.utc).timestamp() * 1000)
            tx.metadata = {**(tx.metadata or {}), "cancel_time": cancel_time, "cancel_reason": reason}
            await self.db.flush()

            return self.json_rpc_result({
                "transaction": str(tx.id),
                "cancel_time": cancel_time,
                "state": -2
            }, id_val)

        elif tx.status == "cancelled":
            cancel_time = tx.metadata.get("cancel_time") if tx.metadata else int(tx.created_at.timestamp() * 1000)
            state = -2 if tx.metadata and "perform_time" in tx.metadata else -1
            return self.json_rpc_result({
                "transaction": str(tx.id),
                "cancel_time": cancel_time,
                "state": state
            }, id_val)
        else:
            return self.json_rpc_error(-31008, "Transaction state is invalid", id_val)

    async def _payme_check_transaction(self, params: dict, id_val: Any) -> dict:
        payme_tx_id = params.get("id")
        stmt = select(WalletTransaction).where(WalletTransaction.provider_transaction_id == payme_tx_id)
        res = await self.db.execute(stmt)
        tx = res.scalar_one_or_none()

        if not tx:
            return self.json_rpc_error(-31001, "Transaction not found", id_val)

        create_time = int(tx.created_at.timestamp() * 1000)
        perform_time = tx.metadata.get("perform_time", 0) if tx.metadata else 0
        cancel_time = tx.metadata.get("cancel_time", 0) if tx.metadata else 0
        reason = tx.metadata.get("cancel_reason") if tx.metadata else None

        state = 1
        if tx.status == "completed":
            state = 2
        elif tx.status == "cancelled":
            state = -2 if perform_time > 0 else -1

        return self.json_rpc_result({
            "create_time": create_time,
            "perform_time": perform_time,
            "cancel_time": cancel_time,
            "transaction": str(tx.id),
            "state": state,
            "reason": reason
        }, id_val)
