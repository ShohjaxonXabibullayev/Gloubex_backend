import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.modules.auth.models import User
from app.core.security import hash_password

@pytest.mark.asyncio
async def test_register_success_email(client: AsyncClient, db: AsyncSession):
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email_telefon_raqami": "user@gmail.com",
            "full_name": "Sherzod Karimov",
            "password": "Password123",
            "password_confirm": "Password123",
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["is_new_user"] is True

    # Verify user is in DB
    result = await db.execute(select(User).where(User.email == "user@gmail.com"))
    user = result.scalar_one_or_none()
    assert user is not None
    assert user.first_name == "Sherzod"
    assert user.last_name == "Karimov"
    assert user.hashed_password is not None


@pytest.mark.asyncio
async def test_register_success_phone(client: AsyncClient, db: AsyncSession):
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email_telefon_raqami": "+998901234567",
            "full_name": "Sherzod",
            "password": "Password123",
            "password_confirm": "Password123",
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["is_new_user"] is True

    # Verify user is in DB
    result = await db.execute(select(User).where(User.phone == "+998901234567"))
    user = result.scalar_one_or_none()
    assert user is not None
    assert user.first_name == "Sherzod"
    assert user.last_name is None


@pytest.mark.asyncio
async def test_register_password_mismatch(client: AsyncClient):
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email_telefon_raqami": "user@gmail.com",
            "full_name": "Sherzod Karimov",
            "password": "Password123",
            "password_confirm": "Different123",
        }
    )
    assert response.status_code == 422  # Pydantic validation error


@pytest.mark.asyncio
async def test_register_duplicate_email(client: AsyncClient, db: AsyncSession):
    # Register first
    await client.post(
        "/api/v1/auth/register",
        json={
            "email_telefon_raqami": "user@gmail.com",
            "full_name": "User One",
            "password": "Password123",
            "password_confirm": "Password123",
        }
    )

    # Register second with same email
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email_telefon_raqami": "user@gmail.com",
            "full_name": "User Two",
            "password": "Password123",
            "password_confirm": "Password123",
        }
    )
    assert response.status_code == 400
    assert response.json()["error_code"] == "EMAIL_ALREADY_EXISTS"


@pytest.mark.asyncio
async def test_login_success(client: AsyncClient, db: AsyncSession):
    # Register first
    await client.post(
        "/api/v1/auth/register",
        json={
            "email_telefon_raqami": "user@gmail.com",
            "full_name": "Sherzod Karimov",
            "password": "Password123",
            "password_confirm": "Password123",
        }
    )

    # Login
    response = await client.post(
        "/api/v1/auth/login",
        json={
            "login": "user@gmail.com",
            "password": "Password123",
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["is_new_user"] is False


@pytest.mark.asyncio
async def test_login_invalid_password(client: AsyncClient):
    # Register first
    await client.post(
        "/api/v1/auth/register",
        json={
            "email_telefon_raqami": "user@gmail.com",
            "full_name": "Sherzod Karimov",
            "password": "Password123",
            "password_confirm": "Password123",
        }
    )

    # Login with wrong password
    response = await client.post(
        "/api/v1/auth/login",
        json={
            "login": "user@gmail.com",
            "password": "WrongPassword123",
        }
    )
    assert response.status_code == 400
    assert response.json()["error_code"] == "INVALID_CREDENTIALS"


@pytest.mark.asyncio
async def test_refresh_token_success(client: AsyncClient):
    # Register user
    res = await client.post(
        "/api/v1/auth/register",
        json={
            "email_telefon_raqami": "user@gmail.com",
            "full_name": "Sherzod Karimov",
            "password": "Password123",
            "password_confirm": "Password123",
        }
    )
    refresh_token = res.json()["refresh_token"]

    # Refresh token
    response = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert "refresh_token" in data


@pytest.mark.asyncio
async def test_logout_success(client: AsyncClient):
    # Register user
    res = await client.post(
        "/api/v1/auth/register",
        json={
            "email_telefon_raqami": "user@gmail.com",
            "full_name": "Sherzod Karimov",
            "password": "Password123",
            "password_confirm": "Password123",
        }
    )
    access_token = res.json()["access_token"]

    # Logout
    headers = {"Authorization": f"Bearer {access_token}"}
    response = await client.post("/api/v1/auth/logout", headers=headers)
    assert response.status_code == 200
    assert response.json()["success"] is True


@pytest.mark.asyncio
async def test_google_auth_new_user_without_phone(client: AsyncClient):
    # Google sign-up does not require a phone number: the mobile client
    # (features/auth/widgets/google_sign_in_button.dart) never sends one, and
    # google_auth() creates the user with phone=NULL. The phone is collected
    # later, when the user first needs it.
    response = await client.post(
        "/api/v1/auth/google",
        json={"id_token": "mock_google_id123_new@gmail.com_John_Doe"}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["is_new_user"] is True
    assert "access_token" in data


@pytest.mark.asyncio
async def test_google_auth_new_user_success(client: AsyncClient, db: AsyncSession):
    # Provide phone number
    response = await client.post(
        "/api/v1/auth/google",
        json={
            "id_token": "mock_google_id123_new@gmail.com_John_Doe",
            "phone": "+998901111111"
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["is_new_user"] is True

    # Verify user registered in DB
    result = await db.execute(select(User).where(User.google_id == "id123"))
    user = result.scalar_one_or_none()
    assert user is not None
    assert user.phone == "+998901111111"
    assert user.email == "new@gmail.com"
    assert user.first_name == "John"
    assert user.last_name == "Doe"


@pytest.mark.asyncio
async def test_google_auth_existing_user_by_google_id(client: AsyncClient):
    # 1. Create a user via Google Auth
    await client.post(
        "/api/v1/auth/google",
        json={
            "id_token": "mock_google_id123_new@gmail.com_John_Doe",
            "phone": "+998901111111"
        }
    )

    # 2. Login again with same google_id (phone not needed)
    response = await client.post(
        "/api/v1/auth/google",
        json={"id_token": "mock_google_id123_new@gmail.com_John_Doe"}
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["is_new_user"] is False


@pytest.mark.asyncio
async def test_apple_auth_existing_user_by_email(client: AsyncClient, db: AsyncSession):
    # 1. Register user
    user = User(
        phone="+998902222222",
        first_name="TestUser",
        email="appleuser@gmail.com",
        is_verified=True,
    )
    db.add(user)
    await db.commit()

    # 2. Login with Apple using the same email (should link account)
    response = await client.post(
        "/api/v1/auth/apple",
        json={"identity_token": "mock_apple_apple123_appleuser@gmail.com"}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["is_new_user"] is False

    # Check that apple_id is now linked in DB
    result = await db.execute(select(User).where(User.phone == "+998902222222"))
    user_updated = result.scalar_one()
    assert user_updated.apple_id == "apple123"
