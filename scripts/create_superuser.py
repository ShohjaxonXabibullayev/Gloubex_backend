"""
Super Admin yaratish skripti.
Ishlatish:
    .\\venv\\Scripts\\python scripts\\create_superuser.py
"""
import asyncio
import sys
import uuid
from pathlib import Path

# scripts/ lives one level below the project root, which is where `app` is.
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Load .env manually
from dotenv import load_dotenv
load_dotenv(dotenv_path=PROJECT_ROOT / ".env")

import os
from sqlalchemy import String, Boolean, Float, Integer, DateTime, Column, text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    phone = Column(String(20), unique=True, nullable=True, index=True)
    first_name = Column(String(100), nullable=True)
    last_name = Column(String(100), nullable=True)
    email = Column(String(255), unique=True, nullable=True)
    is_active = Column(Boolean, default=True)
    is_verified = Column(Boolean, default=False)
    role = Column(String(20), default="user", nullable=False)
    identity_status = Column(String(20), default="unverified", nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    print("❌ DATABASE_URL topilmadi .env da!")
    sys.exit(1)


async def create_superuser():
    from sqlalchemy import select

    engine = create_async_engine(DATABASE_URL, echo=False)
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with SessionLocal() as db:
        print("\n=== [GLOUBEX] Super Admin Yaratish ===\n")

        phone = input("Telefon raqam (masalan: +998901234567): ").strip()
        first_name = input("Ism: ").strip()
        last_name = input("Familiya (ixtiyoriy): ").strip() or None
        email_input = input("Email (ixtiyoriy): ").strip() or None

        # Check if user with phone already exists
        existing = await db.execute(select(User).where(User.phone == phone))
        user = existing.scalar_one_or_none()

        if user:
            print(f"\n[!]  Ushbu raqamda foydalanuvchi mavjud: {user.first_name} {user.last_name}")
            confirm = input("Ushbu foydalanuvchini super_admin qilib belgilaylikmi? (ha/yo'q): ").strip().lower()
            if confirm not in ("ha", "h", "yes", "y"):
                print("[x] Bekor qilindi.")
                return
            user.role = "super_admin"
            user.is_active = True
            await db.commit()
            print(f"\n[OK] {user.first_name} {user.last_name or ''} ({user.phone}) -- super_admin qilib belgilandi!")
        else:
            new_user = User(
                id=uuid.uuid4(),
                phone=phone,
                first_name=first_name,
                last_name=last_name,
                email=email_input,
                role="super_admin",
                is_active=True,
                is_verified=True,
                identity_status="verified",
            )
            db.add(new_user)
            await db.commit()
            await db.refresh(new_user)

            print(f"\n[OK] Super Admin muvaffaqiyatli yaratildi!")
            print(f"   ID     : {new_user.id}")
            print(f"   Telefon: {new_user.phone}")
            print(f"   Ism    : {new_user.first_name} {new_user.last_name or ''}")
            print(f"   Role   : {new_user.role}")

        print("\n[INFO] Admin panelga kirish yo'l-yo'riq:")
        print("   1. POST /api/v1/auth/send-otp  ->  {\"phone\": \"<telefon raqam>\"}")
        print("   2. POST /api/v1/auth/verify-otp ->  {\"phone\": \"...\", \"code\": \"123456\"} (DEBUG modda)")
        print("   3. Qaytgan access_token ni saqlang")
        print("   4. GET  /api/v1/admin/dashboard  ->  Authorization: Bearer <token>\n")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(create_superuser())
