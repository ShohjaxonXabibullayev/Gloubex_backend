import pytest
import pytest_asyncio
from unittest.mock import patch, AsyncMock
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
