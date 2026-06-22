import pytest
import pytest_asyncio
from unittest.mock import patch, AsyncMock
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from uuid import uuid4
from PIL import Image
import io

from app.modules.auth.models import User
from app.modules.categories.models import Category
from app.modules.listings.models import Listing, ListingImage, Favorite
from app.core.security import create_access_token

@pytest_asyncio.fixture
async def test_data(db: AsyncSession) -> tuple[User, str, Category]:
    # 1. Create a user
    user = User(
        phone="+998901112233",
        first_name="Vali",
        last_name="Karimov",
        email="vali@gmail.com",
    )
    db.add(user)
    
    # 2. Create a category
    cat = Category(
        name_uz="Elektronika",
        name_ru="Электроника",
        slug="elektronika",
    )
    db.add(cat)
    await db.commit()
    await db.refresh(user)
    await db.refresh(cat)
    
    token = create_access_token(user_id=str(user.id), extra_claims={"role": user.role})
    return user, token, cat

@pytest.mark.asyncio
async def test_create_listing_success(client: AsyncClient, db: AsyncSession, test_data: tuple[User, str, Category]):
    user, token, cat = test_data
    headers = {"Authorization": f"Bearer {token}"}
    
    payload = {
        "category_id": cat.id,
        "title": "Samsung Galaxy S24 Ultra",
        "description": "Yangi qutida, 1 yil kafolat, ochilmagan.",
        "price": 12000000.0,
        "currency": "UZS",
        "is_negotiable": True,
        "condition": "new",
        "region": "Tashkent",
        "city": "Chilonzor",
        "contact_type": "both"
    }

    with patch("app.core.search.search_service.index_listing", new_callable=AsyncMock) as mock_index:
        response = await client.post("/api/v1/listings", headers=headers, json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "active"
        assert "id" in data
        mock_index.assert_called_once()
        
        # Verify in DB
        import uuid
        result = await db.execute(select(Listing).where(Listing.id == uuid.UUID(data["id"])))
        listing = result.scalar_one_or_none()
        assert listing is not None
        assert listing.title == "Samsung Galaxy S24 Ultra"

@pytest.mark.asyncio
async def test_get_listings_and_detail(client: AsyncClient, db: AsyncSession, test_data: tuple[User, str, Category]):
    user, token, cat = test_data
    
    # Add an active listing
    listing = Listing(
        user_id=user.id,
        category_id=cat.id,
        title="Chevrolet Gentra",
        description="Ideal holatda, gaz qo'yilgan.",
        price=140000000.0,
        status="active"
    )
    db.add(listing)
    await db.commit()
    await db.refresh(listing)

    # 1. Test get list
    response = await client.get("/api/v1/listings")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 1
    assert data["items"][0]["title"] == "Chevrolet Gentra"

    # 2. Test get detail
    detail_res = await client.get(f"/api/v1/listings/{listing.id}")
    assert detail_res.status_code == 200
    detail_data = detail_res.json()
    assert detail_data["title"] == "Chevrolet Gentra"
    assert detail_data["seller_name"] == "Vali Karimov"

@pytest.mark.asyncio
async def test_update_delete_listing(client: AsyncClient, db: AsyncSession, test_data: tuple[User, str, Category]):
    user, token, cat = test_data
    headers = {"Authorization": f"Bearer {token}"}
    
    listing = Listing(
        user_id=user.id,
        category_id=cat.id,
        title="Laptop Lenovo Legion 5",
        description="Core i7, RTX 3060, 16GB RAM.",
        price=1100.0,
        currency="USD",
        status="active"
    )
    db.add(listing)
    await db.commit()
    await db.refresh(listing)

    # 1. Update listing
    with patch("app.core.search.search_service.index_listing", new_callable=AsyncMock) as mock_index:
        update_res = await client.patch(
            f"/api/v1/listings/{listing.id}",
            headers=headers,
            json={"title": "Lenovo Legion 5 Pro", "price": 1050.0}
        )
        assert update_res.status_code == 200
        mock_index.assert_called_once()
        
        await db.refresh(listing)
        assert listing.title == "Lenovo Legion 5 Pro"
        assert listing.price == 1050.0

    # 2. Delete listing (archives it)
    with patch("app.core.search.search_service.remove_listing", new_callable=AsyncMock) as mock_remove:
        delete_res = await client.delete(f"/api/v1/listings/{listing.id}", headers=headers)
        assert delete_res.status_code == 200
        mock_remove.assert_called_once_with(listing.id)
        
        await db.refresh(listing)
        assert listing.status == "archived"

@pytest.mark.asyncio
async def test_image_upload_and_delete(client: AsyncClient, db: AsyncSession, test_data: tuple[User, str, Category]):
    user, token, cat = test_data
    headers = {"Authorization": f"Bearer {token}"}
    
    listing = Listing(
        user_id=user.id,
        category_id=cat.id,
        title="Test Listing with Images",
        description="Just a test for uploading photos.",
        status="active"
    )
    db.add(listing)
    await db.commit()
    await db.refresh(listing)

    # Generate dummy image bytes
    img = Image.new('RGB', (100, 100), color = 'blue')
    img_bytes = io.BytesIO()
    img.save(img_bytes, format='JPEG')
    img_bytes.seek(0)
    
    files = {"file": ("product.jpg", img_bytes.read(), "image/jpeg")}

    with patch("app.core.storage.storage.upload_file", new_callable=AsyncMock) as mock_upload, \
         patch("app.core.search.search_service.index_listing", new_callable=AsyncMock) as mock_index:
        
        mock_upload.side_effect = lambda data, filename, content_type: f"http://s3/{filename}"
        
        # 1. Upload image
        upload_res = await client.post(
            f"/api/v1/listings/{listing.id}/images",
            headers=headers,
            files=files
        )
        assert upload_res.status_code == 200
        image_data = upload_res.json()
        assert image_data["is_cover"] is True
        assert "listings/" in image_data["image_url"]
        mock_index.assert_called_once()
        
        # Verify in DB
        result = await db.execute(select(ListingImage).where(ListingImage.listing_id == listing.id))
        images = result.scalars().all()
        assert len(images) == 1
        
        # 2. Delete image
        with patch("app.core.storage.storage.delete_file", new_callable=AsyncMock) as mock_delete:
            mock_delete.return_value = True
            delete_res = await client.delete(
                f"/api/v1/listings/{listing.id}/images/{images[0].id}",
                headers=headers
            )
            assert delete_res.status_code == 200
            mock_delete.assert_any_call(images[0].image_url)
            mock_delete.assert_any_call(images[0].thumbnail_url)
            
            # Check DB is empty
            empty_result = await db.execute(select(ListingImage).where(ListingImage.listing_id == listing.id))
            assert len(empty_result.scalars().all()) == 0

@pytest.mark.asyncio
async def test_toggle_favorite(client: AsyncClient, db: AsyncSession, test_data: tuple[User, str, Category]):
    user, token, cat = test_data
    headers = {"Authorization": f"Bearer {token}"}
    
    listing = Listing(
        user_id=user.id,
        category_id=cat.id,
        title="Favorited Item",
        description="This will be favorited.",
        status="active"
    )
    db.add(listing)
    await db.commit()
    await db.refresh(listing)

    # 1. Add to favorites
    fav_res = await client.post(f"/api/v1/listings/{listing.id}/favorite", headers=headers)
    assert fav_res.status_code == 200
    assert fav_res.json()["is_favorited"] is True

    result = await db.execute(select(Favorite).where(Favorite.listing_id == listing.id))
    assert result.scalar_one_or_none() is not None

    # Verify favorites count increased
    await db.refresh(listing)
    assert listing.favorites_count == 1

    # 2. Remove from favorites
    unfav_res = await client.post(f"/api/v1/listings/{listing.id}/favorite", headers=headers)
    assert unfav_res.status_code == 200
    assert unfav_res.json()["is_favorited"] is False

    result_after = await db.execute(select(Favorite).where(Favorite.listing_id == listing.id))
    assert result_after.scalar_one_or_none() is None

@pytest.mark.asyncio
async def test_meilisearch_query_integration(client: AsyncClient, db: AsyncSession, test_data: tuple[User, str, Category]):
    user, token, cat = test_data
    
    # Add active listings
    listing1 = Listing(user_id=user.id, category_id=cat.id, title="iPhone 14 Pro", description="Blue color", price=1000.0, status="active")
    listing2 = Listing(user_id=user.id, category_id=cat.id, title="iPhone 15 Pro", description="Titanium", price=1200.0, status="active")
    db.add_all([listing1, listing2])
    await db.commit()
    await db.refresh(listing1)
    await db.refresh(listing2)

    with patch("app.core.search.search_service.search_listings", new_callable=AsyncMock) as mock_search:
        # Mock search results returning 1 matched ID
        mock_search.return_value = (1, [listing2.id])
        
        response = await client.get("/api/v1/listings?q=iPhone")
        assert response.status_code == 200
        data = response.json()
        
        # Should return list containing only listing2 as per mock
        assert data["total"] == 1
        assert len(data["items"]) == 1
        assert data["items"][0]["title"] == "iPhone 15 Pro"
        mock_search.assert_called_once()
