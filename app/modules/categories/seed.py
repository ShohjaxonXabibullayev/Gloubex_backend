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
            {
                "name_uz": "Bolalar kiyimi",
                "name_ru": "Детская одежда",
                "name_en": "Children's Clothing",
                "slug": "children-clothing",
                "children": [
                    {
                        "name_uz": "O'g'il bolalar kiyimi",
                        "name_ru": "Одежда для мальчиков",
                        "name_en": "Boys' Clothing",
                        "slug": "boys-clothing",
                        "children": [
                            {"name_uz": "Ustki kiyim", "name_ru": "Верхняя одежда", "name_en": "Outerwear", "slug": "boys-outerwear"},
                            {"name_uz": "Shim va shortilar", "name_ru": "Брюки и шорты", "name_en": "Pants & Shorts", "slug": "boys-pants-shorts"},
                            {"name_uz": "Kombinezonlar", "name_ru": "Комбинезоны", "name_en": "Jumpsuits", "slug": "boys-jumpsuits"},
                            {"name_uz": "Sviterlar va tolstovkalar", "name_ru": "Свитеры и толстовки", "name_en": "Sweaters & Hoodies", "slug": "boys-sweaters-hoodies"},
                            {"name_uz": "Futbolkalar va maykalar", "name_ru": "Футболки и майки", "name_en": "T-shirts & Tanks", "slug": "boys-tshirts-tanks"},
                            {"name_uz": "Ko'ylaklar", "name_ru": "Рубашки", "name_en": "Shirts", "slug": "boys-shirts"},
                            {"name_uz": "Pidjaklar va kostyumlar", "name_ru": "Пиджаки и костюмы", "name_en": "Blazers & Suits", "slug": "boys-suits"},
                            {"name_uz": "Ichki kiyim va uy kiyimi", "name_ru": "Нижнее белье и домашняя одежда", "name_en": "Underwear & Homewear", "slug": "boys-underwear-homewear"},
                            {"name_uz": "Plyaj kiyimlari", "name_ru": "Пляжная одежда", "name_en": "Beachwear", "slug": "boys-beachwear"},
                            {"name_uz": "Aksessuarlar", "name_ru": "Аксессуары", "name_en": "Accessories", "slug": "boys-accessories"},
                            {"name_uz": "Boshqa", "name_ru": "Другое", "name_en": "Other", "slug": "boys-clothing-other"},
                        ],
                    },
                    {
                        "name_uz": "Qizlar uchun kiyim-kechak",
                        "name_ru": "Одежда для девочек",
                        "name_en": "Girls' Clothing",
                        "slug": "girls-clothing",
                        "children": [
                            {"name_uz": "Ustki kiyim", "name_ru": "Верхняя одежда", "name_en": "Outerwear", "slug": "girls-outerwear"},
                            {"name_uz": "Ko'ylaklar va yubkalar", "name_ru": "Платья и юбки", "name_en": "Dresses & Skirts", "slug": "girls-dresses-skirts"},
                            {"name_uz": "Shim va shortilar", "name_ru": "Брюки и шорты", "name_en": "Pants & Shorts", "slug": "girls-pants-shorts"},
                            {"name_uz": "Kombinezonlar", "name_ru": "Комбинезоны", "name_en": "Jumpsuits", "slug": "girls-jumpsuits"},
                            {"name_uz": "Sviterlar va tolstovkalar", "name_ru": "Свитеры и толстовки", "name_en": "Sweaters & Hoodies", "slug": "girls-sweaters-hoodies"},
                            {"name_uz": "Futbolkalar va toplar", "name_ru": "Футболки и топы", "name_en": "T-shirts & Tops", "slug": "girls-tshirts-tops"},
                            {"name_uz": "Bluzkalar va ko'ylaklar", "name_ru": "Блузки и рубашки", "name_en": "Blouses & Shirts", "slug": "girls-blouses-shirts"},
                            {"name_uz": "Pidjaklar va kostyumlar", "name_ru": "Пиджаки и костюмы", "name_en": "Blazers & Suits", "slug": "girls-suits"},
                            {"name_uz": "Ichki kiyim va uy kiyimi", "name_ru": "Нижнее белье и домашняя одежда", "name_en": "Underwear & Homewear", "slug": "girls-underwear-homewear"},
                            {"name_uz": "Plyaj kiyimlari", "name_ru": "Пляжная одежда", "name_en": "Beachwear", "slug": "girls-beachwear"},
                            {"name_uz": "Aksessuarlar", "name_ru": "Аксессуары", "name_en": "Accessories", "slug": "girls-accessories"},
                            {"name_uz": "Boshqa", "name_ru": "Другое", "name_en": "Other", "slug": "girls-clothing-other"},
                        ],
                    },
                    {
                        "name_uz": "Chaqaloqlar kiyimi",
                        "name_ru": "Одежда для малышей",
                        "name_en": "Baby Clothing",
                        "slug": "baby-clothing",
                        "children": [
                            {"name_uz": "Kombinezonlar", "name_ru": "Комбинезоны", "name_en": "Jumpsuits", "slug": "baby-jumpsuits"},
                            {"name_uz": "Komplektlar", "name_ru": "Комплекты", "name_en": "Sets", "slug": "baby-sets"},
                            {"name_uz": "Sliplar va bodilar", "name_ru": "Слипы и боди", "name_en": "Sleepsuits & Bodysuits", "slug": "baby-bodysuits"},
                            {"name_uz": "Ustki kiyim", "name_ru": "Верхняя одежда", "name_en": "Outerwear", "slug": "baby-outerwear"},
                            {"name_uz": "Chiqish konverti", "name_ru": "Конверт на выписку", "name_en": "Hospital Swaddle", "slug": "baby-swaddle"},
                            {"name_uz": "Aksessuarlar", "name_ru": "Аксессуары", "name_en": "Accessories", "slug": "baby-accessories"},
                            {"name_uz": "Etiklar", "name_ru": "Пинетки", "name_en": "Baby Shoes", "slug": "baby-shoes"},
                            {"name_uz": "Boshqa", "name_ru": "Другое", "name_en": "Other", "slug": "baby-clothing-other"},
                        ],
                    },
                ],
            },
            {
                "name_uz": "Bolalar oyoq kiyimi",
                "name_ru": "Детская обувь",
                "name_en": "Children's Shoes",
                "slug": "children-shoes",
                "children": [
                    {
                        "name_uz": "Qizchalar uchun poyafzal",
                        "name_ru": "Обувь для девочек",
                        "name_en": "Girls' Shoes",
                        "slug": "girls-shoes",
                        "children": [
                            {"name_uz": "Krossovkalar va kedlar", "name_ru": "Кроссовки и кеды", "name_en": "Sneakers & Trainers", "slug": "girls-sneakers"},
                            {"name_uz": "Etiklar va botinkalar", "name_ru": "Сапоги и ботинки", "name_en": "Boots", "slug": "girls-boots"},
                            {"name_uz": "Tuflilar va bosonojkalar", "name_ru": "Туфли и босоножки", "name_en": "Heels & Sandals", "slug": "girls-heels-sandals"},
                            {"name_uz": "Sandallar va shippaklar", "name_ru": "Сандали и тапочки", "name_en": "Sandals & Slippers", "slug": "girls-sandals-slippers"},
                            {"name_uz": "Sport oyoq kiyimi", "name_ru": "Спортивная обувь", "name_en": "Sports Footwear", "slug": "girls-sport-shoes"},
                            {"name_uz": "Uy oyoq kiyimi", "name_ru": "Домашняя обувь", "name_en": "Home Footwear", "slug": "girls-home-shoes"},
                            {"name_uz": "Boshqa", "name_ru": "Другое", "name_en": "Other", "slug": "girls-shoes-other"},
                        ],
                    },
                    {
                        "name_uz": "O'g'il bolalar uchun poyafzal",
                        "name_ru": "Обувь для мальчиков",
                        "name_en": "Boys' Shoes",
                        "slug": "boys-shoes",
                        "children": [
                            {"name_uz": "Etiklar", "name_ru": "Сапоги", "name_en": "Boots", "slug": "boys-boots"},
                            {"name_uz": "Botinkalar va tuflilar", "name_ru": "Ботинки и туфли", "name_en": "Ankle Boots & Shoes", "slug": "boys-ankle-boots"},
                            {"name_uz": "Krossovkalar va kedlar", "name_ru": "Кроссовки и кеды", "name_en": "Sneakers & Trainers", "slug": "boys-sneakers"},
                            {"name_uz": "Sandallar va shippaklar", "name_ru": "Сандали и тапочки", "name_en": "Sandals & Slippers", "slug": "boys-sandals-slippers"},
                            {"name_uz": "Sport oyoq kiyimi", "name_ru": "Спортивная обувь", "name_en": "Sports Footwear", "slug": "boys-sport-shoes"},
                            {"name_uz": "Uy oyoq kiyimi", "name_ru": "Домашняя обувь", "name_en": "Home Footwear", "slug": "boys-home-shoes"},
                            {"name_uz": "Boshqa", "name_ru": "Другое", "name_en": "Other", "slug": "boys-shoes-other"},
                        ],
                    },
                    {
                        "name_uz": "Kichkintoylar uchun poyafzal",
                        "name_ru": "Обувь для малышей",
                        "name_en": "Toddler Shoes",
                        "slug": "toddler-shoes",
                        "children": [
                            {"name_uz": "Etiklar", "name_ru": "Сапоги", "name_en": "Boots", "slug": "toddler-boots"},
                            {"name_uz": "Botinkalar", "name_ru": "Ботинки", "name_en": "Ankle Boots", "slug": "toddler-ankle-boots"},
                            {"name_uz": "Sandallar va shippaklar", "name_ru": "Сандали и тапочки", "name_en": "Sandals & Slippers", "slug": "toddler-sandals-slippers"},
                            {"name_uz": "Krossovka va kedalar", "name_ru": "Кроссовки и кеды", "name_en": "Sneakers", "slug": "toddler-sneakers"},
                            {"name_uz": "Boshqa", "name_ru": "Другое", "name_en": "Other", "slug": "toddler-shoes-other"},
                        ],
                    },
                ],
            },
            {
                "name_uz": "Bolalar kolyaskalari",
                "name_ru": "Детские коляски",
                "name_en": "Strollers",
                "slug": "strollers",
                "children": [
                    {"name_uz": "Oddiy kolyaskalar", "name_ru": "Прогулочные коляски", "name_en": "Standard Strollers", "slug": "standard-strollers"},
                    {"name_uz": "Transformerlashadigan kolyaskalar", "name_ru": "Коляски-трансформеры", "name_en": "Transformer Strollers", "slug": "transformer-strollers"},
                    {"name_uz": "Beshik kolyaskalar", "name_ru": "Люльки-коляски", "name_en": "Bassinet Strollers", "slug": "bassinet-strollers"},
                    {"name_uz": "Egizaklar uchun kolyaskalar", "name_ru": "Коляски для двойни", "name_en": "Twin Strollers", "slug": "twin-strollers"},
                    {"name_uz": "Aksessuarlar va butlovchi qismlar", "name_ru": "Аксессуары и запчасти", "name_en": "Accessories & Spare Parts", "slug": "stroller-accessories"},
                ],
            },
            {"name_uz": "Bolalar avtoo'rindiqlari", "name_ru": "Детские автокресла", "name_en": "Car Seats", "slug": "car-seats"},
            {
                "name_uz": "Bolalar mebeli",
                "name_ru": "Детская мебель",
                "name_en": "Children's Furniture",
                "slug": "children-furniture",
                "children": [
                    {"name_uz": "Bolalar manejlari", "name_ru": "Детские манежи", "name_en": "Playpens", "slug": "playpens"},
                    {"name_uz": "Bolalar karavotlari va beshiklar", "name_ru": "Детские кровати и колыбели", "name_en": "Kids Beds & Cribs", "slug": "kids-beds-cribs"},
                    {"name_uz": "Bolalar stullari va stollari", "name_ru": "Детские стулья и столы", "name_en": "Kids Chairs & Tables", "slug": "kids-chairs-tables"},
                    {"name_uz": "Bolalar garniturlari", "name_ru": "Детские гарнитуры", "name_en": "Kids Furniture Sets", "slug": "kids-furniture-sets"},
                    {"name_uz": "Bolalar mebel to'plamlari", "name_ru": "Комплекты детской мебели", "name_en": "Kids Room Sets", "slug": "kids-room-sets"},
                    {"name_uz": "Bolalar matraslari", "name_ru": "Детские матрасы", "name_en": "Kids Mattresses", "slug": "kids-mattresses"},
                    {"name_uz": "Bolalar shezlonglari", "name_ru": "Детские шезлонги", "name_en": "Kids Loungers", "slug": "kids-loungers"},
                    {"name_uz": "Bolalar shkaflari", "name_ru": "Детские шкафы", "name_en": "Kids Wardrobes", "slug": "kids-wardrobes"},
                    {"name_uz": "Bolalar kreslolari", "name_ru": "Детские кресла", "name_en": "Kids Armchairs", "slug": "kids-armchairs"},
                    {"name_uz": "Bolalar komodlari", "name_ru": "Детские комоды", "name_en": "Kids Dressers", "slug": "kids-dressers"},
                    {"name_uz": "Karavot panellari", "name_ru": "Панели кровати", "name_en": "Bed Panels", "slug": "kids-bed-panels"},
                ],
            },
            {
                "name_uz": "O'yinchoqlar",
                "name_ru": "Игрушки",
                "name_en": "Toys",
                "slug": "toys",
                "children": [
                    {"name_uz": "Konstruktorlar", "name_ru": "Конструкторы", "name_en": "Construction Sets", "slug": "construction-sets"},
                    {"name_uz": "Qo'g'irchoqlar va aksessuarlar", "name_ru": "Куклы и аксессуары", "name_en": "Dolls & Accessories", "slug": "dolls-accessories"},
                    {"name_uz": "Qo'ng'iroqchalar va tish chiqarish o'yinchoqlari", "name_ru": "Погремушки и прорезыватели", "name_en": "Rattles & Teethers", "slug": "rattles-teethers"},
                    {"name_uz": "Yumshoq o'yinchoqlar", "name_ru": "Мягкие игрушки", "name_en": "Soft Toys", "slug": "soft-toys"},
                    {"name_uz": "Mashinalar va texnika", "name_ru": "Машинки и техника", "name_en": "Cars & Vehicles", "slug": "toy-cars-vehicles"},
                    {"name_uz": "Ijodiy mahsulotlar", "name_ru": "Творческие наборы", "name_en": "Creative Sets", "slug": "creative-sets"},
                    {"name_uz": "O'yinchoq qurollar", "name_ru": "Игрушечное оружие", "name_en": "Toy Weapons", "slug": "toy-weapons"},
                    {"name_uz": "Chaqaloqlar uchun rivojlantiruvchi o'yinchoqlar", "name_ru": "Развивающие игрушки для малышей", "name_en": "Baby Development Toys", "slug": "baby-dev-toys"},
                    {"name_uz": "Pazzllar va boshqotirmalar", "name_ru": "Пазлы и головоломки", "name_en": "Puzzles & Brain Games", "slug": "puzzles-brain-games"},
                    {"name_uz": "Stol o'yinlari", "name_ru": "Настольные игры", "name_en": "Board Games", "slug": "board-games"},
                    {"name_uz": "O'yinchoq figuralar", "name_ru": "Фигурки", "name_en": "Toy Figures", "slug": "toy-figures"},
                    {"name_uz": "Robotlar va transformatorlar", "name_ru": "Роботы и трансформеры", "name_en": "Robots & Transformers", "slug": "robots-transformers"},
                    {"name_uz": "Boshqa", "name_ru": "Другое", "name_en": "Other", "slug": "toys-other"},
                ],
            },
            {
                "name_uz": "Bolalar transporti",
                "name_ru": "Детский транспорт",
                "name_en": "Children's Transport",
                "slug": "children-transport",
                "children": [
                    {"name_uz": "Bolalar samokatlari", "name_ru": "Детские самокаты", "name_en": "Kids Scooters", "slug": "kids-scooters"},
                    {"name_uz": "Bolalar velosipedlari va yugurish velosipedlari", "name_ru": "Детские велосипеды и беговелы", "name_en": "Kids Bikes & Balance Bikes", "slug": "kids-bikes"},
                    {"name_uz": "Bolalar elektromobillari", "name_ru": "Детские электромобили", "name_en": "Kids Electric Cars", "slug": "kids-electric-cars"},
                    {"name_uz": "Bolalar roliklari", "name_ru": "Детские ролики", "name_en": "Kids Roller Skates", "slug": "kids-roller-skates"},
                    {"name_uz": "Bolalar yuritkichlari", "name_ru": "Детские ходунки", "name_en": "Baby Walkers", "slug": "baby-walkers"},
                    {"name_uz": "Ehtiyot qismlar va aksessuarlar", "name_ru": "Запчасти и аксессуары", "name_en": "Spare Parts & Accessories", "slug": "transport-accessories"},
                    {"name_uz": "Boshqa", "name_ru": "Другое", "name_en": "Other", "slug": "kids-transport-other"},
                ],
            },
            {
                "name_uz": "Oziqlantirish",
                "name_ru": "Детское питание и кормление",
                "name_en": "Feeding",
                "slug": "children-feeding",
                "children": [
                    {"name_uz": "Bolalar ovqatlari", "name_ru": "Детское питание", "name_en": "Baby Food", "slug": "baby-food"},
                    {"name_uz": "Bolalar vitaminlari", "name_ru": "Детские витамины", "name_en": "Baby Vitamins", "slug": "baby-vitamins"},
                    {"name_uz": "Sut sog'ish moslamalari", "name_ru": "Молокоотсосы", "name_en": "Breast Pumps", "slug": "breast-pumps"},
                    {"name_uz": "Bolalar butilkalar va so'rg'ichlar", "name_ru": "Детские бутылочки и соски", "name_en": "Baby Bottles & Pacifiers", "slug": "bottles-pacifiers"},
                    {"name_uz": "Butilka isitgichlari va sterilizator", "name_ru": "Подогреватели и стерилизаторы", "name_en": "Warmers & Sterilizers", "slug": "warmers-sterilizers"},
                    {"name_uz": "Bolalar idish-tovoqlari", "name_ru": "Детская посуда", "name_en": "Baby Tableware", "slug": "baby-tableware"},
                    {"name_uz": "Boshqa", "name_ru": "Другое", "name_en": "Other", "slug": "feeding-other"},
                ],
            },
            {
                "name_uz": "Maktab o'quvchilari uchun mahsulotlar",
                "name_ru": "Товары для школьников",
                "name_en": "School Supplies",
                "slug": "school-supplies",
                "children": [
                    {"name_uz": "Maktab ryukzaklari", "name_ru": "Школьные рюкзаки", "name_en": "School Backpacks", "slug": "school-backpacks"},
                    {"name_uz": "Maktab kanselyariyasi", "name_ru": "Школьная канцелярия", "name_en": "School Stationery", "slug": "school-stationery"},
                    {"name_uz": "Chizmachilik anjomlari", "name_ru": "Принадлежности для рисования", "name_en": "Drawing Supplies", "slug": "drawing-supplies"},
                    {"name_uz": "Maktab darsliklari va o'quv qo'llanmalari", "name_ru": "Учебники и учебные пособия", "name_en": "Textbooks & Study Guides", "slug": "textbooks-study-guides"},
                    {"name_uz": "Boshqa", "name_ru": "Другое", "name_en": "Other", "slug": "school-supplies-other"},
                ],
            },
            {"name_uz": "Boshqa bolalar mahsulotlari", "name_ru": "Другие детские товары", "name_en": "Other Children's Goods", "slug": "other-kids-goods"},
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
            {
                "name_uz": "Sutkalik ijarasi",
                "name_ru": "Посуточная аренда",
                "name_en": "Daily Rent",
                "slug": "daily-rent",
                "children": [
                    {"name_uz": "Hostel", "name_ru": "Хостелы", "name_en": "Hostels", "slug": "daily-hostels"},
                    {"name_uz": "Mehmonxonalar / Otellar", "name_ru": "Гостиницы / Отели", "name_en": "Hotels", "slug": "daily-hotels"},
                    {"name_uz": "Kvartiralar", "name_ru": "Квартиры", "name_en": "Apartments", "slug": "daily-apartments-rent"},
                    {"name_uz": "Uy / Dacha", "name_ru": "Дома / Дачи", "name_en": "Houses / Dachas", "slug": "daily-houses-rent"},
                    {"name_uz": "Dam olish maskanlari", "name_ru": "Зоны отдыха", "name_en": "Resorts", "slug": "daily-resorts"},
                ],
            },
            {
                "name_uz": "Kvartiralar",
                "name_ru": "Квартиры",
                "name_en": "Apartments",
                "slug": "apartments",
                "children": [
                    {"name_uz": "Ijara uzoq muddatga", "name_ru": "Аренда долгосрочная", "name_en": "Long-term Rent", "slug": "apartments-rent"},
                    {"name_uz": "Sotish", "name_ru": "Продажа", "name_en": "Sale", "slug": "apartments-sale"},
                    {"name_uz": "Ayirboshlash", "name_ru": "Обмен", "name_en": "Exchange", "slug": "apartments-exchange"},
                ],
            },
            {
                "name_uz": "Xususiy uylar",
                "name_ru": "Дома",
                "name_en": "Houses",
                "slug": "houses",
                "children": [
                    {"name_uz": "Ijara uzoq muddatga", "name_ru": "Аренда долгосрочная", "name_en": "Long-term Rent", "slug": "houses-rent"},
                    {"name_uz": "Sotish", "name_ru": "Продажа", "name_en": "Sale", "slug": "houses-sale"},
                    {"name_uz": "Ayirboshlash", "name_ru": "Обмен", "name_en": "Exchange", "slug": "houses-exchange"},
                ],
            },
            {
                "name_uz": "Yer uchastkasi",
                "name_ru": "Земельные участки",
                "name_en": "Land Plots",
                "slug": "land-plots",
                "children": [
                    {"name_uz": "Ijara", "name_ru": "Аренда", "name_en": "Rent", "slug": "land-rent"},
                    {"name_uz": "Sotish", "name_ru": "Продажа", "name_en": "Sale", "slug": "land-sale"},
                ],
            },
            {
                "name_uz": "Garajlar / turargohlar",
                "name_ru": "Гаражи / стоянки",
                "name_en": "Garages / Parking",
                "slug": "garages-parking",
                "children": [
                    {"name_uz": "Ijara", "name_ru": "Аренда", "name_en": "Rent", "slug": "garage-rent"},
                    {"name_uz": "Sotish", "name_ru": "Продажа", "name_en": "Sale", "slug": "garage-sale"},
                ],
            },
            {
                "name_uz": "Tijorat binolari",
                "name_ru": "Коммерческая недвижимость",
                "name_en": "Commercial Real Estate",
                "slug": "commercial-estate",
                "children": [
                    {"name_uz": "Ijara", "name_ru": "Аренда", "name_en": "Rent", "slug": "commercial-rent"},
                    {"name_uz": "Sotish", "name_ru": "Продажа", "name_en": "Sale", "slug": "commercial-sale"},
                ],
            },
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
            {"name_uz": "Chakana savdo-sotuvlar", "name_ru": "Розничная торговля / продажи", "name_en": "Retail Sales", "slug": "job-retail-sales"},
            {"name_uz": "Transport / logistika / cmbor", "name_ru": "Транспорт / логистика / склад", "name_en": "Transport / Logistics / Warehouse", "slug": "job-transport-logistics"},
            {"name_uz": "Qurilish", "name_ru": "Строительство", "name_en": "Construction", "slug": "job-construction"},
            {"name_uz": "Barlar-restoranlar", "name_ru": "Бары-рестораны", "name_en": "Bars & Restaurants", "slug": "job-restaurants"},
            {"name_uz": "Yurist / buxgalteriya / moliya", "name_ru": "Юриспруденция / бухгалтерия / финансы", "name_en": "Legal / Accounting / Finance", "slug": "job-finance-legal"},
            {"name_uz": "Qo'riqlash-xavfsizlik", "name_ru": "Охрана / безопасность", "name_en": "Guard & Security", "slug": "job-security"},
            {"name_uz": "Uy xodimlari", "name_ru": "Домашний персонал", "name_en": "Domestic Staff", "slug": "job-domestic-staff"},
            {"name_uz": "Go'zallik-fitnes-sport", "name_ru": "Красота / фитнес / спорт", "name_en": "Beauty / Fitness / Sports", "slug": "job-beauty-sports"},
            {"name_uz": "Turizm / mehmonxona / o'yin-kulgi", "name_ru": "Туризм / гостиницы / развлечения", "name_en": "Tourism / Hotels / Entertainment", "slug": "job-tourism-hotels"},
            {"name_uz": "Ta'lim", "name_ru": "Образование / обучение", "name_en": "Education", "slug": "job-education"},
            {"name_uz": "Madaniyat-san'at", "name_ru": "Культура / искусство / развлечения", "name_en": "Culture & Art", "slug": "job-culture-art"},
            {"name_uz": "Tibbiyot-farmatsiya", "name_ru": "Медицина / фармация", "name_en": "Medicine & Pharmacy", "slug": "job-medicine"},
            {"name_uz": "It-telekom-kompyuterlar", "name_ru": "IT / телеком / компьютеры", "name_en": "IT / Telecom / Computers", "slug": "job-it"},
            {"name_uz": "Ko'chmas mulk", "name_ru": "Недвижимость", "name_en": "Real Estate (Jobs)", "slug": "job-real-estate"},
            {"name_uz": "Marketing-reklama-dizayn", "name_ru": "Маркетинг / реклама / дизайн", "name_en": "Marketing / Advertising / Design", "slug": "job-marketing"},
            {"name_uz": "Ishlab chiqarish-energetika", "name_ru": "Производство / энергетика", "name_en": "Manufacturing / Energy", "slug": "job-manufacturing"},
            {"name_uz": "Menejment / HR menejer / Ofis", "name_ru": "Менеджмент / HR / Офис", "name_en": "Management / HR / Office", "slug": "job-management-office"},
            {"name_uz": "Avtoservis", "name_ru": "Автосервис", "name_en": "Car Service", "slug": "job-auto-service"},
            {"name_uz": "Xizmat ko'rsatish / tozalash ishlari", "name_ru": "Сервис / уборка / обслуживание", "name_en": "Cleaning & Services", "slug": "job-cleaning-service"},
            {"name_uz": "Boshqa mashg'ulotlar", "name_ru": "Другие занятия", "name_en": "Other Occupations", "slug": "job-other"},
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

        async def insert_category(data: dict, parent_id: int = None, emoji: str = None):
            item_data = dict(data)
            children = item_data.pop("children", [])
            
            current_emoji = item_data.get("emoji") or emoji
            
            cat_obj = Category(
                name_uz=item_data["name_uz"],
                name_ru=item_data["name_ru"],
                name_en=item_data.get("name_en"),
                slug=item_data["slug"],
                emoji=current_emoji,
                icon_url=item_data.get("icon_url"),
                sort_order=item_data.get("sort_order", 0),
                parent_id=parent_id
            )
            session.add(cat_obj)
            await session.flush()
            
            for idx, child in enumerate(children):
                child_data = dict(child)
                child_data.setdefault("sort_order", idx + 1)
                await insert_category(child_data, parent_id=cat_obj.id, emoji=current_emoji)

        for i, cat_data in enumerate(CATEGORIES):
            cat_data_copy = dict(cat_data)
            cat_data_copy.setdefault("sort_order", i + 1)
            await insert_category(cat_data_copy)

        await session.commit()
        print(f"✅ Seeded {len(CATEGORIES)} categories with recursive subcategories")


if __name__ == "__main__":
    asyncio.run(seed_categories())
