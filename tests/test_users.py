import pytest
import pytest_asyncio
from unittest.mock import patch, AsyncMock, MagicMock
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.modules.auth.models import User
from app.core.security import create_access_token

@pytest_asyncio.fixture
async def authenticated_user(db: AsyncSession) -> tuple[User, str]:
    user = User(
        phone="+998909999999",
        first_name="Jasur",
        last_name="Bazarov",
        email="jasur@gmail.com",
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    
    token = create_access_token(user_id=str(user.id), extra_claims={"role": user.role})
    return user, token

@pytest.mark.asyncio
async def test_get_me_success(client: AsyncClient, authenticated_user: tuple[User, str]):
    user, token = authenticated_user
    headers = {"Authorization": f"Bearer {token}"}

    response = await client.get("/api/v1/users/me", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["first_name"] == "Jasur"
    assert data["phone"] == "+998909999999"

@pytest.mark.asyncio
async def test_update_me_success(client: AsyncClient, db: AsyncSession, authenticated_user: tuple[User, str]):
    user, token = authenticated_user
    headers = {"Authorization": f"Bearer {token}"}

    response = await client.patch(
        "/api/v1/users/me",
        headers=headers,
        json={"first_name": "Jasurbek", "city": "Tashkent"}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["first_name"] == "Jasurbek"
    assert data["city"] == "Tashkent"

    result = await db.execute(select(User).where(User.id == user.id))
    db_user = result.scalar_one()
    assert db_user.first_name == "Jasurbek"
    assert db_user.city == "Tashkent"

@pytest.mark.asyncio
async def test_get_public_profile_success(client: AsyncClient, authenticated_user: tuple[User, str]):
    user, _ = authenticated_user
    
    response = await client.get(f"/api/v1/users/{user.id}")
    assert response.status_code == 200
    data = response.json()
    assert data["first_name"] == "Jasur"
    assert "phone" in data

@pytest.mark.asyncio
async def test_get_public_profile_not_found(client: AsyncClient):
    import uuid
    random_uuid = uuid.uuid4()
    response = await client.get(f"/api/v1/users/{random_uuid}")
    assert response.status_code == 404

@pytest.mark.asyncio
async def test_upload_avatar_success(client: AsyncClient, authenticated_user: tuple[User, str]):
    _, token = authenticated_user
    headers = {"Authorization": f"Bearer {token}"}

    from PIL import Image
    import io
    img = Image.new('RGB', (1, 1), color = 'red')
    img_bytes = io.BytesIO()
    img.save(img_bytes, format='JPEG')
    img_bytes.seek(0)
    
    files = {"file": ("avatar.jpg", img_bytes.read(), "image/jpeg")}

    with patch("app.core.storage.storage.upload_file", new_callable=AsyncMock) as mock_upload:
        mock_upload.return_value = "http://localhost:9000/gloubex-media/avatars/test_avatar.jpg"
        
        response = await client.post(
            "/api/v1/users/me/avatar",
            headers=headers,
            files=files
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["avatar_url"] == "http://localhost:9000/gloubex-media/avatars/test_avatar.jpg"
        mock_upload.assert_called_once()

@pytest.mark.asyncio
async def test_get_me_no_phone_success(client: AsyncClient, db: AsyncSession):
    user = User(
        phone=None,
        first_name="Jasur",
        last_name="Bazarov",
        email="jasur_no_phone@gmail.com",
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    
    token = create_access_token(user_id=str(user.id), extra_claims={"role": user.role})
    headers = {"Authorization": f"Bearer {token}"}

    response = await client.get("/api/v1/users/me", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["first_name"] == "Jasur"
    assert data["phone"] is None


@pytest.mark.asyncio
async def test_get_my_stats(client: AsyncClient, db: AsyncSession, authenticated_user: tuple[User, str]):
    user, token = authenticated_user
    headers = {"Authorization": f"Bearer {token}"}

    from app.modules.categories.models import Category
    from app.modules.listings.models import Listing, Favorite
    from app.modules.chat.models import Conversation

    # 1. Create a category
    cat = Category(
        name_uz="Elektronika",
        name_ru="Электроника",
        slug="elektronika-stats",
    )
    db.add(cat)
    await db.commit()
    await db.refresh(cat)

    # 2. Add listing
    listing = Listing(
        user_id=user.id,
        category_id=cat.id,
        title="Chevrolet Gentra",
        description="Ideal holatda, gaz qo'yilgan.",
        price=140000000.0,
        status="active"
    )
    db.add(listing)
    await db.flush()

    # 3. Add favorite
    fav = Favorite(user_id=user.id, listing_id=listing.id)
    db.add(fav)

    # 4. Create another user for conversation
    other_user = User(
        phone="+998901112244",
        first_name="Vali",
        last_name="Bazarov",
        email="vali_stats@gmail.com",
    )
    db.add(other_user)
    await db.commit()
    await db.refresh(listing)
    await db.refresh(other_user)

    # 5. Create conversation
    conv = Conversation(
        listing_id=listing.id,
        buyer_id=other_user.id,
        seller_id=user.id,
        is_blocked=False,
    )
    db.add(conv)
    await db.commit()

    # 6. Fetch stats
    response = await client.get("/api/v1/users/me/stats", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["listings_count"] == 1
    assert data["favorites_count"] == 1
    assert data["chats_count"] == 1


@pytest.mark.asyncio
async def test_delete_account_with_dependents(db: AsyncSession):
    """Regression for the admin-panel "Internal Server Error" on user delete.

    A user who owns a listing / device / favorite used to crash deletion:
    User.listings/devices/seller_wallet are relationships whose child FK is
    NOT NULL, so SQLAlchemy's default ``session.delete(user)`` first tried to
    NULL those children out and hit the constraint. The admin panel now routes
    through ``delete_account`` (same as in-app deletion), which removes every
    dependent row explicitly. Deleting a user with dependents must succeed and
    leave nothing behind.
    """
    from app.modules.auth.models import User as UserModel, Device
    from app.modules.categories.models import Category
    from app.modules.listings.models import Listing, Favorite
    from app.modules.users.service import UserService

    user = UserModel(
        phone="+998901234567",
        first_name="Del",
        last_name="User",
        email="del_user@gmail.com",
    )
    db.add(user)
    await db.flush()

    cat = Category(name_uz="Kat", name_ru="Кат", slug="kat-del")
    db.add(cat)
    await db.flush()

    listing = Listing(
        user_id=user.id,
        category_id=cat.id,
        title="Item",
        description="desc",
        price=1000.0,
        status="active",
    )
    db.add(listing)
    db.add(Device(user_id=user.id, device_type="ios", fcm_token="tok123"))
    await db.flush()

    db.add(Favorite(user_id=user.id, listing_id=listing.id))
    await db.flush()

    uid = user.id

    # Previously raised IntegrityError -> surfaced as 500 in the admin panel.
    await UserService(db).delete_account(user)
    await db.flush()

    assert (
        await db.execute(select(UserModel).where(UserModel.id == uid))
    ).scalar_one_or_none() is None
    assert (
        await db.execute(select(Listing).where(Listing.user_id == uid))
    ).scalar_one_or_none() is None
    assert (
        await db.execute(select(Device).where(Device.user_id == uid))
    ).scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_admin_cannot_delete_own_account():
    """The signed-in admin must not be able to delete themselves from the panel.

    The guard short-circuits on the session token before any DB work, so this
    needs no database — a mock request carrying the admin's own id as the
    session token is enough.
    """
    import uuid
    from app.modules.admin.views import UserAdmin, AdminActionBlocked

    admin_id = uuid.uuid4()
    request = MagicMock()
    request.session = {"token": str(admin_id)}

    with pytest.raises(AdminActionBlocked):
        await UserAdmin().delete_model(request, str(admin_id))

