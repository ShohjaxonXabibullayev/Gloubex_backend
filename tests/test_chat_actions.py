import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import uuid

from app.modules.auth.models import User
from app.modules.categories.models import Category
from app.modules.listings.models import Listing
from app.modules.chat.models import Conversation, Message, Report
from app.core.security import create_access_token

@pytest_asyncio.fixture
async def chat_data(db: AsyncSession) -> tuple[User, str, User, str, Conversation]:
    # Create buyer
    buyer = User(
        phone="+998901112233",
        first_name="Buyer",
        last_name="Test",
        email="buyer@gmail.com",
    )
    # Create seller
    seller = User(
        phone="+998904445566",
        first_name="Seller",
        last_name="Test",
        email="seller@gmail.com",
    )
    db.add_all([buyer, seller])
    
    # Create category & listing
    cat = Category(name_uz="Test Cat", name_ru="Test Cat", slug="test-cat")
    db.add(cat)
    await db.commit()
    await db.refresh(buyer)
    await db.refresh(seller)
    await db.refresh(cat)
    
    listing = Listing(
        user_id=seller.id,
        category_id=cat.id,
        title="Test Listing",
        description="Desc",
        price=1000.0,
        currency="UZS",
        status="active"
    )
    db.add(listing)
    await db.commit()
    await db.refresh(listing)
    
    # Create conversation
    conv = Conversation(
        listing_id=listing.id,
        buyer_id=buyer.id,
        seller_id=seller.id,
        is_blocked=False,
    )
    db.add(conv)
    
    await db.commit()
    await db.refresh(conv)
    
    buyer_token = create_access_token(user_id=str(buyer.id), extra_claims={"role": buyer.role})
    seller_token = create_access_token(user_id=str(seller.id), extra_claims={"role": seller.role})
    
    return buyer, buyer_token, seller, seller_token, conv

@pytest.mark.asyncio
async def test_block_conversation(client: AsyncClient, db: AsyncSession, chat_data: tuple[User, str, User, str, Conversation]):
    buyer, buyer_token, seller, seller_token, conv = chat_data
    headers = {"Authorization": f"Bearer {buyer_token}"}
    
    # Block conversation
    response = await client.post(f"/api/v1/conversations/{conv.id}/block", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["is_blocked"] is True

    # Verify database state
    stmt = select(Conversation).where(Conversation.id == conv.id)
    res = await db.execute(stmt)
    updated_conv = res.scalar_one()
    assert updated_conv.is_blocked is True

@pytest.mark.asyncio
async def test_report_conversation(client: AsyncClient, db: AsyncSession, chat_data: tuple[User, str, User, str, Conversation]):
    buyer, buyer_token, seller, seller_token, conv = chat_data
    headers = {"Authorization": f"Bearer {buyer_token}"}
    
    # Report conversation
    payload = {
        "reason": "spam",
        "description": "Sending unwanted links"
    }
    response = await client.post(f"/api/v1/conversations/{conv.id}/report", json=payload, headers=headers)
    assert response.status_code == 200
    assert response.json()["status"] == "success"

    # Verify report created in database
    stmt = select(Report).where(Report.reporter_id == buyer.id)
    res = await db.execute(stmt)
    report = res.scalar_one()
    assert report.reason == "spam"
    assert report.reported_user_id == seller.id
    assert report.listing_id == conv.listing_id

@pytest.mark.asyncio
async def test_delete_conversation(client: AsyncClient, db: AsyncSession, chat_data: tuple[User, str, User, str, Conversation]):
    buyer, buyer_token, seller, seller_token, conv = chat_data
    headers = {"Authorization": f"Bearer {buyer_token}"}
    
    # Delete conversation
    response = await client.delete(f"/api/v1/conversations/{conv.id}", headers=headers)
    assert response.status_code == 200
    assert response.json()["status"] == "success"

    # Verify conversation deleted in database
    stmt = select(Conversation).where(Conversation.id == conv.id)
    res = await db.execute(stmt)
    deleted_conv = res.scalar_one_or_none()
    assert deleted_conv is None
