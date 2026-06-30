"""Seed initial categories into the database."""
import asyncio
from sqlalchemy import select
from app.database import async_session, init_db
from app.modules.categories.models import Category

# Import all other models to register them with SQLAlchemy
from app.modules.auth.models import User, Device, OTPCode
from app.modules.listings.models import Listing, ListingImage, Favorite
from app.modules.orders.models import Order, Transaction, Escrow, SellerWallet, Withdrawal
from app.modules.chat.models import Conversation, Message, Report


CATEGORIES = [
    {
        "name_uz": "Bolalar dunyosi",
        "name_ru": "Детский мир",
        "name_en": "Children's World",
        "slug": "kids-world",
        "emoji": "🧸",
        "sort_order": 1,
        "children": [
            {"name_uz": "Bolalar kiyimi", "name_ru": "Детская одежда", "name_en": "Children's Clothing", "slug": "children-clothing"},
            {"name_uz": "Bolalar poyabzali", "name_ru": "Детская обувь", "name_en": "Children's Shoes", "slug": "children-shoes"},
            {"name_uz": "Bolalar aravachalari", "name_ru": "Детские коляски", "name_en": "Strollers", "slug": "strollers"},
            {"name_uz": "Bolalar mebeli", "name_ru": "Детская мебель", "name_en": "Children's Furniture", "slug": "children-furniture"},
            {"name_uz": "O'yinchoqlar", "name_ru": "Игрушки", "name_en": "Toys", "slug": "toys"},
            {"name_uz": "Boshqa bolalar tovarlari", "name_ru": "Другие детские товары", "name_en": "Other Children's Goods", "slug": "other-kids-goods"},
        ],
    },
    {
        "name_uz": "Ko'chmas mulk",
        "name_ru": "Недвижимость",
        "name_en": "Real Estate",
        "slug": "real-estate",
        "emoji": "🔑",
        "sort_order": 2,
        "children": [
            {"name_uz": "Sutkalik ijarasi", "name_ru": "Посуточная аренда", "name_en": "Daily Rent", "slug": "daily-rent"},
            {"name_uz": "Kvartiralar", "name_ru": "Квартиры", "name_en": "Apartments", "slug": "apartments"},
            {"name_uz": "Xususiy uylar", "name_ru": "Дома", "name_en": "Houses", "slug": "houses"},
            {"name_uz": "Yer uchastkasi", "name_ru": "Земельные участки", "name_en": "Land Plots", "slug": "land-plots"},
            {"name_uz": "Garajlar / turargohlar", "name_ru": "Гаражи / стоянки", "name_en": "Garages / Parking", "slug": "garages-parking"},
            {"name_uz": "Tijorat binolari", "name_ru": "Коммерческая недвижимость", "name_en": "Commercial Real Estate", "slug": "commercial-estate"},
        ],
    },
    {
        "name_uz": "Transport",
        "name_ru": "Транспорт",
        "name_en": "Transport",
        "slug": "transport",
        "emoji": "🚗",
        "sort_order": 3,
        "children": [
            {"name_uz": "Yengil avtomashinalar", "name_ru": "Легковые автомобили", "name_en": "Cars", "slug": "cars"},
            {"name_uz": "Avto ehtiyot qismlari va aksessuarlar", "name_ru": "Автозапчасти и аксессуары", "name_en": "Auto Parts & Accessories", "slug": "auto-parts"},
            {"name_uz": "Shinalar, disklar va g'ildiraklar", "name_ru": "Шины, диски и колеса", "name_en": "Tires & Rims", "slug": "tires-wheels"},
            {"name_uz": "Moto", "name_ru": "Мото", "name_en": "Motorcycles", "slug": "motorcycles"},
            {"name_uz": "Moto ehtiyot qismlari va aksessuarlar", "name_ru": "Мотозапчасти и аксессуары", "name_en": "Moto Parts & Accessories", "slug": "moto-parts"},
            {"name_uz": "Boshqa transport", "name_ru": "Другой транспорт", "name_en": "Other Transport", "slug": "other-transport"},
            {"name_uz": "Avtobuslar", "name_ru": "Автобусы", "name_en": "Buses", "slug": "buses"},
            {"name_uz": "Yuk mashinalari", "name_ru": "Грузовики", "name_en": "Trucks", "slug": "trucks"},
            {"name_uz": "Tirkamalar", "name_ru": "Прицепы", "name_en": "Trailers", "slug": "trailers"},
            {"name_uz": "Maxsus texnika", "name_ru": "Спецтехника", "name_en": "Special Equipment", "slug": "special-machinery"},
            {"name_uz": "Qishloq xo'jalik texnikasi", "name_ru": "Сельхозтехника", "name_en": "Agricultural Machinery", "slug": "agri-machinery"},
            {"name_uz": "Maxsus texnika uchun qismlar", "name_ru": "Запчасти для спецтехники", "name_en": "Special Machinery Parts", "slug": "special-parts"},
            {"name_uz": "Suv transporti", "name_ru": "Водный транспорт", "name_en": "Water Transport", "slug": "water-transport"},
            {"name_uz": "Boshqa ehtiyot qismlar", "name_ru": "Другие запчасти", "name_en": "Other Spare Parts", "slug": "other-parts"},
        ],
    },
    {
        "name_uz": "Ish",
        "name_ru": "Работа",
        "name_en": "Jobs",
        "slug": "jobs",
        "emoji": "💼",
        "sort_order": 4,
        "children": [
            {"name_uz": "Qurilish", "name_ru": "Строительство", "name_en": "Construction", "slug": "job-construction"},
            {"name_uz": "Savdo / sotuvlar", "name_ru": "Продажи", "name_en": "Sales", "slug": "job-sales"},
            {"name_uz": "Transport / logistika", "name_ru": "Транспорт / логистика", "name_en": "Transport / Logistics", "slug": "job-transport"},
            {"name_uz": "Ma'muriyat / kotibiyat", "name_ru": "Административный персонал", "name_en": "Admin / Secretarial", "slug": "job-admin"},
            {"name_uz": "IT / telekom / kompyuterlar", "name_ru": "IT / телеком / компьютеры", "name_en": "IT / Telecom", "slug": "job-it"},
            {"name_uz": "Marketing / reklama / dizayn", "name_ru": "Маркетинг / реклама / дизайн", "name_en": "Marketing / Design", "slug": "job-marketing"},
            {"name_uz": "Turizm / mehmonxonalar / umumiy ovqatlanish", "name_ru": "Туризм / гостиницы / общепит", "name_en": "Tourism / Catering", "slug": "job-tourism"},
            {"name_uz": "Ishlab chiqarish / energetika", "name_ru": "Производство / энергетика", "name_en": "Manufacturing / Energy", "slug": "job-manufacturing"},
            {"name_uz": "Boshqa vakansiyalar", "name_ru": "Другие вакансии", "name_en": "Other Vacancies", "slug": "job-other"},
        ],
    },
    {
        "name_uz": "Hayvonlar",
        "name_ru": "Животные",
        "name_en": "Animals",
        "slug": "animals",
        "emoji": "🐶",
        "sort_order": 5,
        "children": [
            {"name_uz": "Itlar", "name_ru": "Собаки", "name_en": "Dogs", "slug": "dogs"},
            {"name_uz": "Mushuklar", "name_ru": "Кошки", "name_en": "Cats", "slug": "cats"},
            {"name_uz": "Qushlar", "name_ru": "Птицы", "name_en": "Birds", "slug": "birds"},
            {"name_uz": "Kemiruvchilar", "name_ru": "Грызуны", "name_en": "Rodents", "slug": "rodents"},
            {"name_uz": "Baliqlar", "name_ru": "Аквариумистика", "name_en": "Fish", "slug": "fish"},
            {"name_uz": "Qishloq xo'jalik hayvonlari", "name_ru": "Сельхоз животные", "name_en": "Farm Animals", "slug": "farm-animals"},
            {"name_uz": "Boshqa hayvonlar", "name_ru": "Другие животные", "name_en": "Other Animals", "slug": "other-animals"},
            {"name_uz": "Uy hayvonlari uchun tovarlar", "name_ru": "Товары для животных", "name_en": "Pet Supplies", "slug": "pet-supplies"},
        ],
    },
    {
        "name_uz": "Uy va bog'",
        "name_ru": "Дом и сад",
        "name_en": "Home & Garden",
        "slug": "home-garden",
        "emoji": "🛋️",
        "sort_order": 6,
        "children": [
            {"name_uz": "Mebel", "name_ru": "Мебель", "name_en": "Furniture", "slug": "furniture"},
            {"name_uz": "Maishiy texnika", "name_ru": "Бытовая техника", "name_en": "Appliances", "slug": "appliances"},
            {"name_uz": "Idish-tovoqlar / oshxona jihozlari", "name_ru": "Посуда / кухонная утварь", "name_en": "Kitchenware", "slug": "kitchenware"},
            {"name_uz": "Bog' jihozlari", "name_ru": "Садовый инвентарь", "name_en": "Garden Equipment", "slug": "garden-equipment"},
            {"name_uz": "Uy dekoratsiyasi", "name_ru": "Предметы интерьера", "name_en": "Home Decor", "slug": "home-decor"},
            {"name_uz": "Qurilish / ta'mirlash", "name_ru": "Строительство / ремонт", "name_en": "Construction & Repair", "slug": "home-repair"},
            {"name_uz": "Boshqa uy tovarlari", "name_ru": "Другие товары для дома", "name_en": "Other Home Goods", "slug": "other-home-goods"},
        ],
    },
    {
        "name_uz": "Elektr jihozlari",
        "name_ru": "Электроника",
        "name_en": "Electronics",
        "slug": "electronics",
        "emoji": "🔌",
        "sort_order": 7,
        "children": [
            {"name_uz": "Telefonlar", "name_ru": "Телефоны", "name_en": "Phones", "slug": "phones"},
            {"name_uz": "Kompyuterlar", "name_ru": "Компьютеры", "name_en": "Computers", "slug": "computers"},
            {"name_uz": "Noutbuklar", "name_ru": "Ноутбуки", "name_en": "Laptops", "slug": "laptops"},
            {"name_uz": "Planshetlar", "name_ru": "Планшеты", "name_en": "Tablets", "slug": "tablets"},
            {"name_uz": "Audio texnika", "name_ru": "Аудиотехника", "name_en": "Audio Equipment", "slug": "audio-equipment"},
            {"name_uz": "TV va video", "name_ru": "ТВ и видео", "name_en": "TV & Video", "slug": "tv-video"},
            {"name_uz": "O'yin pristavkalari", "name_ru": "Игровые приставки", "name_en": "Gaming Consoles", "slug": "gaming-consoles"},
            {"name_uz": "Aksessuarlar", "name_ru": "Аксессуары", "name_en": "Accessories", "slug": "electronics-accessories"},
            {"name_uz": "Boshqa elektronika", "name_ru": "Другая электроника", "name_en": "Other Electronics", "slug": "other-electronics"},
        ],
    },
    {
        "name_uz": "Xizmatlar",
        "name_ru": "Услуги",
        "name_en": "Services",
        "slug": "services",
        "emoji": "🛠️",
        "sort_order": 8,
        "children": [
            {"name_uz": "Qurilish / ta'mirlash xizmatlari", "name_ru": "Строительство / ремонт / уборка", "name_en": "Construction & Cleaning Services", "slug": "srv-construction"},
            {"name_uz": "Transport xizmatlari", "name_ru": "Авто / перевозки", "name_en": "Transportation Services", "slug": "srv-transport"},
            {"name_uz": "Enagalar / qarovchilar", "name_ru": "Няни / сиделки", "name_en": "Nannies & Caregivers", "slug": "srv-care"},
            {"name_uz": "Tarjimonlar / matnlar", "name_ru": "Переводы / тексты", "name_en": "Translation & Writing", "slug": "srv-translation"},
            {"name_uz": "Go'zallik / sog'liq xizmatlari", "name_ru": "Красота / здоровье", "name_en": "Beauty & Health Services", "slug": "srv-beauty"},
            {"name_uz": "Boshqa xizmatlar", "name_ru": "Другие услуги", "name_en": "Other Services", "slug": "srv-other"},
        ],
    },
    {
        "name_uz": "Moda va stil",
        "name_ru": "Мода и стиль",
        "name_en": "Fashion & Style",
        "slug": "fashion-style",
        "emoji": "👗",
        "sort_order": 9,
        "children": [
            {"name_uz": "Erkaklar kiyimi", "name_ru": "Мужская одежда", "name_en": "Men's Clothing", "slug": "mens-clothing"},
            {"name_uz": "Erkaklar poyabzali", "name_ru": "Мужская обувь", "name_en": "Men's Shoes", "slug": "mens-shoes"},
            {"name_uz": "Ayollar kiyimi", "name_ru": "Женская одежда", "name_en": "Women's Clothing", "slug": "womens-clothing"},
            {"name_uz": "Ayollar poyabzali", "name_ru": "Женская обувь", "name_en": "Women's Shoes", "slug": "womens-shoes"},
            {"name_uz": "Aksessuarlar", "name_ru": "Аксессуары", "name_en": "Accessories", "slug": "fashion-accessories"},
            {"name_uz": "Soatlar", "name_ru": "Часы", "name_en": "Watches", "slug": "watches"},
            {"name_uz": "Go'zallik / kosmetika", "name_ru": "Красота / косметика", "name_en": "Beauty & Cosmetics", "slug": "beauty-cosmetics"},
            {"name_uz": "Boshqa moda tovarlari", "name_ru": "Прочие товары моды", "name_en": "Other Fashion Goods", "slug": "other-fashion"},
        ],
    },
    {
        "name_uz": "Xobbi, dam olish sport",
        "name_ru": "Хобби, отдых и спорт",
        "name_en": "Hobbies, Sport & Leisure",
        "slug": "hobbies-sport",
        "emoji": "⚽",
        "sort_order": 10,
        "children": [
            {"name_uz": "Sport jihozlari", "name_ru": "Спортинвентарь", "name_en": "Sports Equipment", "slug": "sports-equipment"},
            {"name_uz": "Kitoblar", "name_ru": "Книги", "name_en": "Books", "slug": "books"},
            {"name_uz": "Musiqa asboblari", "name_ru": "Музыкальные инструменты", "name_en": "Musical Instruments", "slug": "musical-instruments"},
            {"name_uz": "San'at / kolleksiyalar", "name_ru": "Антиквариат / коллекции", "name_en": "Art & Collectibles", "slug": "art-collectibles"},
            {"name_uz": "Sayohat", "name_ru": "Туризм", "name_en": "Travel", "slug": "travel"},
            {"name_uz": "Boshqa xobbi tovarlari", "name_ru": "Другие товары для хобби", "name_en": "Other Hobby Goods", "slug": "other-hobbies"},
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
