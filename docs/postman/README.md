# Gloubex API Postman & Testing Suite

Ushbu jildda Gloubex API uchun to'liq tayyorlangan **Postman Collection** va **Environment** sozlamalari joylashgan.

---

## Fayllar

1. **`Gloubex_API_Collection.json`** — Barcha endpointlar (Auth, Users, Categories, Listings, Search, Chat, Banners, Notifications, System).
2. **`Gloubex_Local.postman_environment.json`** — Mahalliylashtirilgan o'zgaruvchilar (`base_url`, `access_token`, `refresh_token`, va h.k.).

---

## 🚀 Qanday ishlatiladi?

### 1. Postman-ga import qilish
1. Postman ilovasini oching.
2. Yuqori chap burchakdagi **Import** tugmasini bosing.
3. `Gloubex_API_Collection.json` va `Gloubex_Local.postman_environment.json` fayllarini sudrab tashlang (Drag & Drop).
4. O'ng yuqori burchakdagi Environment tanlash qismidan **"Gloubex Local Environment"** ni tanlang.

### 2. VS Code (Thunder Client / REST Client) da ishlatish
1. Agar siz VS Code ichida **Thunder Client** kengaytmasidan foydalansangiz:
   - *Collections -> Import* tugmasini bosing va `Gloubex_API_Collection.json` ni tanlang.
   - Barcha so'rovlar avtomatik tartiblangan papkalar bilan paydo bo'ladi.

---

## ⚡ Avtomatik JWT Token Boshqaruvi
Ushbu kolleksiyada avtomatlashtirilgan script o'rnatilgan:
- **`01. Authentication -> Login User`** yoki **`Register User`** so'rovini yuborganingizda, serverdan qaytgan `access_token` va `refresh_token` avtomatik tarzda **Environment** o'zgaruvchisiga saqlanadi.
- Barcha keyingi autentifikatsiya talab qiladigan endpointlar (`Users`, `Create Listing`, `Chat` va h.k.) avtomatik ravishda `Bearer {{access_token}}` orqali ishlaydi — siz qo'lda tokenni ko'chirib o'tishingiz shart emas!

---

## 📡 Asosiy modullar ro'yxati

- **00. System & Health**: Server holati va monitoring (`/health`, `/`)
- **01. Authentication**: Ro'yxatdan o'tish, kirish, token yangilash, Google/Apple OAuth, parolni tiklash
- **02. Users & Profile**: Foydalanuvchi profili, statistika, avatar yuklash, akkauntni o'chirish
- **03. Categories**: Kategoriya daraxti va alohida kategoriya ma'lumotlari
- **04. Listings & Marketplace**: E'lonlar katalogi, filtrlar, yangi e'lon berish, sevimlilar (favorites)
- **05. Search**: Meilisearch orqali tezkor qidiruv
- **06. Chat & Messaging**: Xabar almashish, suhbatlar ro'yxati
- **07. Banners & Notifications**: Reklama bannerlari va FCM bildirishnomalari
