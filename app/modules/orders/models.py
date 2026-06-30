import uuid

from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey, Integer,
    String, Text, func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy import JSON
from sqlalchemy.orm import relationship

from app.database import Base


class Order(Base):
    """Order / buyurtma model."""
    __tablename__ = "orders"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_number = Column(String(20), unique=True, nullable=False, index=True)
    buyer_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    seller_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    listing_id = Column(
        UUID(as_uuid=True),
        ForeignKey("listings.id", ondelete="SET NULL"),
        nullable=True,
    )
    amount = Column(Float, nullable=False)
    commission = Column(Float, nullable=False)  # Platform commission amount
    seller_amount = Column(Float, nullable=False)  # Amount seller receives
    currency = Column(String(10), default="UZS")
    status = Column(
        String(20),
        default="pending",
        nullable=False,
        index=True,
    )  # pending, paid, shipped, delivered, completed, disputed, refunded, cancelled
    paid_at = Column(DateTime(timezone=True), nullable=True)
    shipped_at = Column(DateTime(timezone=True), nullable=True)
    delivered_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Relationships
    buyer = relationship("User", foreign_keys=[buyer_id])
    seller = relationship("User", foreign_keys=[seller_id])
    listing = relationship("Listing")
    transactions = relationship("Transaction", back_populates="order")
    escrow = relationship("Escrow", back_populates="order", uselist=False)


class Transaction(Base):
    """Financial transaction record."""
    __tablename__ = "transactions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_id = Column(
        UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    type = Column(
        String(20), nullable=False
    )  # payment, commission, payout, refund
    amount = Column(Float, nullable=False)
    currency = Column(String(10), default="UZS")
    provider = Column(String(20), nullable=True)  # click, payme
    provider_transaction_id = Column(String(100), nullable=True)
    status = Column(
        String(20), default="pending"
    )  # pending, completed, failed
    metadata_ = Column("metadata", JSON, nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    order = relationship("Order", back_populates="transactions")


class Escrow(Base):
    """Escrow — holds funds until delivery is confirmed."""
    __tablename__ = "escrow"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_id = Column(
        UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    amount = Column(Float, nullable=False)
    status = Column(String(20), default="held")  # held, released, refunded
    hold_until = Column(DateTime(timezone=True), nullable=True)
    released_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    order = relationship("Order", back_populates="escrow")


class SellerWallet(Base):
    """Seller wallet / balance."""
    __tablename__ = "seller_wallets"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    balance = Column(Float, default=0.0)
    total_earned = Column(Float, default=0.0)
    total_withdrawn = Column(Float, default=0.0)
    total_commission = Column(Float, default=0.0)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Relationships
    user = relationship("User", back_populates="seller_wallet")


class Withdrawal(Base):
    """Withdrawal request from seller wallet."""
    __tablename__ = "withdrawals"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    amount = Column(Float, nullable=False)
    card_number = Column(String(20), nullable=False)  # Masked: **** **** **** 1234
    status = Column(
        String(20), default="pending"
    )  # pending, processing, completed, rejected
    reject_reason = Column(String(500), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class WalletTransaction(Base):
    """Transactions relating to User Wallet (SellerWallet)."""
    __tablename__ = "wallet_transactions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    wallet_id = Column(
        UUID(as_uuid=True),
        ForeignKey("seller_wallets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    type = Column(String(20), nullable=False)  # deposit, promotion_purchase
    amount = Column(Float, nullable=False)
    currency = Column(String(10), default="UZS")
    status = Column(
        String(20), default="pending"
    )  # pending, completed, failed, cancelled
    provider = Column(String(20), nullable=True)  # payme, click, manual
    provider_transaction_id = Column(String(100), nullable=True)
    metadata_ = Column("metadata", JSON, nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # Relationships
    wallet = relationship("SellerWallet")
