"""Seed initial categories into the database."""
import asyncio
from sqlalchemy import select
from app.database import async_session, init_db
from app.modules.categories.models import Category

# Import all other models to register them with SQLAlchemy
from app.modules.auth.models import User, Device, OTPCode
from app.modules.listings.models import Listing, ListingImage, Favorite
from app.modules.orders.models import Order, Transaction, Escrow, SellerWallet, Withdrawal
from app.modules.chat.models import Conversation, Message, Notification, Report


CATEGORIES = [
    # Top-level categories with subcategories
    {
        "name_uz": "Elektronika",
        "name_ru": "Электроника",
        "name_en": "Electronics",
        "slug": "electronics",
        "emoji": "📱",
        "sort_order": 1,
        "children": [
            {"name_uz": "Telefonlar", "name_ru": "Телефоны", "name_en": "Phones", "slug": "phones"},
            {"name_uz": "Kompyuterlar", "name_ru": "Компьютеры", "name_en": "Computers", "slug": "computers"},
            {"name_uz": "Noutbuklar", "name_ru": "Ноутбуки", "name_en": "Laptops", "slug": "laptops"},
            {"name_uz": "Planshetlar", "name_ru": "Планшеты", "name_en": "Tablets", "slug": "tablets"},
            {"name_uz": "Audio texnika", "name_ru": "Аудиотехника", "name_en": "Audio", "slug": "audio"},
            {"name_uz": "TV va video", "name_ru": "ТВ и видео", "name_en": "TV & Video", "slug": "tv-video"},
            {"name_uz": "O'yin pristavkalari", "name_ru": "Игровые приставки", "name_en": "Gaming", "slug": "gaming"},
            {"name_uz": "Aksessuarlar", "name_ru": "Аксессуары", "name_en": "Accessories", "slug": "electronics-accessories"},
        ],
    },
    {
        "name_uz": "Transport",
        "name_ru": "Транспорт",
        "name_en": "Transport",
        "slug": "transport",
        "emoji": "🚗",
        "sort_order": 2,
        "children": [
            {"name_uz": "Avtomobillar", "name_ru": "Автомобили", "name_en": "Cars", "slug": "cars"},
            {"name_uz": "Mototsikllar", "name_ru": "Мотоциклы", "name_en": "Motorcycles", "slug": "motorcycles"},
            {"name_uz": "Velosipedlar", "name_ru": "Велосипеды", "name_en": "Bicycles", "slug": "bicycles"},
            {"name_uz": "Ehtiyot qismlar", "name_ru": "Запчасти", "name_en": "Parts", "slug": "auto-parts"},
            {"name_uz": "Yuk mashinalari", "name_ru": "Грузовики", "name_en": "Trucks", "slug": "trucks"},
        ],
    },
    {
        "name_uz": "Kiyim va Moda",
        "name_ru": "Одежда и Мода",
        "name_en": "Fashion",
        "slug": "fashion",
        "emoji": "👗",
        "sort_order": 3,
        "children": [
            {"name_uz": "Erkaklar kiyimi", "name_ru": "Мужская одежда", "name_en": "Men's Clothing", "slug": "mens-clothing"},
            {"name_uz": "Ayollar kiyimi", "name_ru": "Женская одежда", "name_en": "Women's Clothing", "slug": "womens-clothing"},
            {"name_uz": "Bolalar kiyimi", "name_ru": "Детская одежда", "name_en": "Kids' Clothing", "slug": "kids-clothing"},
            {"name_uz": "Poyabzallar", "name_ru": "Обувь", "name_en": "Shoes", "slug": "shoes"},
            {"name_uz": "Aksessuarlar", "name_ru": "Аксессуары", "name_en": "Accessories", "slug": "fashion-accessories"},
            {"name_uz": "Soatlar", "name_ru": "Часы", "name_en": "Watches", "slug": "watches"},
        ],
    },
    {
        "name_uz": "Uy va Bog'",
        "name_ru": "Дом и Сад",
        "name_en": "Home & Garden",
        "slug": "home-garden",
        "emoji": "🏠",
        "sort_order": 4,
        "children": [
            {"name_uz": "Mebel", "name_ru": "Мебель", "name_en": "Furniture", "slug": "furniture"},
            {"name_uz": "Maishiy texnika", "name_ru": "Бытовая техника", "name_en": "Appliances", "slug": "appliances"},
            {"name_uz": "Bog' jihozlari", "name_ru": "Садовые принадлежности", "name_en": "Garden", "slug": "garden"},
            {"name_uz": "Uy dekoratsiyasi", "name_ru": "Декор", "name_en": "Decor", "slug": "decor"},
            {"name_uz": "Uy hayvonlari", "name_ru": "Домашние животные", "name_en": "Pets", "slug": "pets"},
        ],
    },
    {
        "name_uz": "Qurilish",
        "name_ru": "Строительство",
        "name_en": "Construction",
        "slug": "construction",
        "emoji": "🏗️",
        "sort_order": 5,
        "children": [
            {"name_uz": "Qurilish materiallari", "name_ru": "Стройматериалы", "name_en": "Materials", "slug": "materials"},
            {"name_uz": "Asboblar", "name_ru": "Инструменты", "name_en": "Tools", "slug": "tools"},
            {"name_uz": "Santexnika", "name_ru": "Сантехника", "name_en": "Plumbing", "slug": "plumbing"},
            {"name_uz": "Elektr jihozlari", "name_ru": "Электрика", "name_en": "Electrical", "slug": "electrical"},
        ],
    },
    {
        "name_uz": "Sport va Hobbi",
        "name_ru": "Спорт и Хобби",
        "name_en": "Sports & Hobbies",
        "slug": "sports-hobbies",
        "emoji": "⚽",
        "sort_order": 6,
        "children": [
            {"name_uz": "Sport jihozlari", "name_ru": "Спортинвентарь", "name_en": "Sports Equipment", "slug": "sports-equipment"},
            {"name_uz": "Kitoblar", "name_ru": "Книги", "name_en": "Books", "slug": "books"},
            {"name_uz": "Musiqa asboblari", "name_ru": "Музыкальные инструменты", "name_en": "Musical Instruments", "slug": "musical-instruments"},
            {"name_uz": "O'yinchoqlar", "name_ru": "Игрушки", "name_en": "Toys", "slug": "toys"},
            {"name_uz": "Sayohat", "name_ru": "Путешествия", "name_en": "Travel", "slug": "travel"},
        ],
    },
    {
        "name_uz": "Boshqa",
        "name_ru": "Другое",
        "name_en": "Other",
        "slug": "other",
        "emoji": "📦",
        "sort_order": 7,
        "children": [
            {"name_uz": "Oziq-ovqat", "name_ru": "Продукты питания", "name_en": "Food", "slug": "food"},
            {"name_uz": "Go'zallik va sog'liq", "name_ru": "Красота и здоровье", "name_en": "Beauty & Health", "slug": "beauty-health"},
            {"name_uz": "Boshqalar", "name_ru": "Прочее", "name_en": "Miscellaneous", "slug": "miscellaneous"},
        ],
    },
]


async def seed_categories():
    """Seed categories into database."""
    async with async_session() as session:
        # Check if categories already exist
        result = await session.execute(select(Category).limit(1))
        if result.scalar_one_or_none():
            print("Categories already seeded. Skipping.")
            return

        for cat_data in CATEGORIES:
            children = cat_data.pop("children", [])

            parent = Category(**cat_data)
            session.add(parent)
            await session.flush()

            for i, child_data in enumerate(children):
                child = Category(
                    **child_data,
                    parent_id=parent.id,
                    emoji=cat_data.get("emoji"),
                    sort_order=i + 1,
                )
                session.add(child)

        await session.commit()
        print(f"✅ Seeded {len(CATEGORIES)} categories with subcategories")


if __name__ == "__main__":
    asyncio.run(seed_categories())
