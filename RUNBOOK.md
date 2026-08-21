# Gloubex — server runbook

Bu hujjat **serverda qo'lda bajariladigan** qadamlar ro'yxati. Kod tomonidagi
tuzatishlar allaqachon repoda; bu yerda faqat sirlarni almashtirish, bazadagi
URL'larni tozalash, portlarni yopish va nginx/TLS ishlari bor.

- Server: `168.119.250.159`
- Domen: `gloubex.uz`
- Loyiha katalogi serverda (misol): `/opt/gloubex/backend` — o'zingizdagi yo'lga moslang.

---

## ⚠️ Boshlashdan oldin o'qing

**1. Tartib muhim.** MinIO 9000-portini **6-bosqichdan oldin yopmang**. Bazada
hozir `http://168.119.250.159:9000/gloubex-media/...` ko'rinishidagi URL'lar bor.
Ular avval `https://gloubex.uz/gloubex-media/...` ga aylantirilishi kerak
(4–5-bosqich), aks holda telefonlarda **allaqachon o'rnatilgan** eski ilova
versiyalarida rasmlar ko'rinmay qoladi.

**2. Ochiq turgan sirlar.** Quyidagilar git tarixida qolgan va GitHub'ga
push qilingan. Tarix qayta yozilmaydi (sizning qaroringiz), shuning uchun
**almashtirish majburiy** — almashtirilgandan keyin tarixdagi qiymat qiymatsiz
bo'ladi:

| Sir | Qayerda | Qadam |
|---|---|---|
| Firebase service account private key | `private_key_id: b06ee5e9b95ffff7723ce10e9c2de62bc530d0ea` | 1 |
| PostgreSQL parol | `tejamkor_user2` foydalanuvchisining paroli — qiymati git tarixida `query_db.py` faylida qolgan | 2 |
| MinIO root parol | eski `docker-compose.yml` dagi default qiymat | 3 |

> Bu jadvalda parollarning **qiymatlari ataylab yozilmagan** — bu fayl git'da
> kuzatiladi. Qiymatlarni ko'rish kerak bo'lsa:
> `git log --all -p -- query_db.py docker-compose.yml | grep -i password`

**3. `DEBUG=false` bo'lishi shart — bu xavfsizlik masalasi.**
`app/modules/auth/service.py:485` da: `DEBUG=true` bo'lsa `mock_` bilan
boshlangan token qabul qilinadi. Ya'ni serverda `DEBUG=true` bo'lsa, kim
bo'lmasin `{"id_token": "mock_google_1_qurbon@gmail.com_A_B"}` yuborib
**istalgan hisobga kirib olishi mumkin**. Hozir production'da `DEBUG=false`
(tekshirilgan), shu holatda qolishi kerak.

**4. Backup.** 4-bosqichda bazani o'zgartiramiz. Undan oldin dump oling.

**5. Serverda `git pull` ni 4.1-qadamdan oldin qilmang.** Yangi
`docker-compose.yml` `.env` da hozir yo'q bo'lgan o'zgaruvchilarni majburiy
talab qiladi (`${POSTGRES_DB:?...}`). Kodni erta tortib olsangiz, `.env`
tuzatilmagunicha **barcha** `docker compose` buyruqlari xato beradi —
`ps` va `logs` ham. Ishlab turgan konteynerlar to'xtamaydi, lekin ularni
boshqarolmay qolasiz. GitHub'ga **push** qilish esa xavfsiz: u serverga
hech qanday ta'sir qilmaydi.

---

## 1-bosqich — Firebase kalitini almashtirish

> **Tartib muhim:** eski kalitni **oxirida** o'chiring. Agar avval o'chirsangiz,
> yangisi hali o'rnatilmagan bo'lib push notification ishlamay qoladi.

### 1.1. Serverda hozir qaysi kalit ishlatilayotganini bilib oling

```bash
ssh root@168.119.250.159
```

Loyiha katalogini aniqlash:

```bash
docker inspect gloubex-backend --format '{{ index .Config.Labels "com.docker.compose.project.working_dir" }}'
```

Konteyner ichida haqiqatan qaysi kalit borligini ko'rish:

```bash
docker exec gloubex-backend python -c "import json; print(json.load(open('firebase-credentials.json'))['private_key_id'])"
```

Uch xil natija bo'lishi mumkin:

| Natija | Ma'nosi |
|---|---|
| `b06ee5e9b95ffff7723ce10e9c2de62bc530d0ea` | **Ochiq qolgan kalit ishlatilmoqda** — almashtirish shoshilinch |
| boshqa hex qiymat | Server boshqa kalitda ishlayapti; almashtirish shart emas, lekin ochiq qolgan kalitni GCP'dan o'chirish kerak (1.5) |
| `No such file or directory` | FCM allaqachon o'chiq (push ishlamayapti). Yangi kalit qo'yish bilan uni yoqib ham qo'yasiz |

### 1.2. Firebase Console'da yangi kalit yaratish

1. https://console.firebase.google.com → `gloubex-98a9b` loyihasi
2. Chap yuqoridagi ⚙️ → **Project settings**
3. **Service accounts** tab
4. Pastdagi **Generate new private key** → **Generate key**
5. JSON fayl kompyuteringizga yuklanadi (`gloubex-98a9b-firebase-adminsdk-....json`)

Bu **yangi** kalit yaratadi; eski kalitlar hali ham ishlaydi — ular 1.5-qadamda
qo'lda o'chiriladi.

### 1.3. Faylni serverga qo'yish

Windows'da Git Bash'dan (1.1 da aniqlangan katalog yo'lini qo'ying):

```bash
scp ~/Downloads/gloubex-98a9b-firebase-adminsdk-*.json root@168.119.250.159:/opt/gloubex/backend/firebase-credentials.json
```

Serverda huquqlarni cheklang:

```bash
chmod 600 /opt/gloubex/backend/firebase-credentials.json
```

### 1.4. Faylni kuchga kiritish

⚠️ **Hozirgi serverda faylni ko'chirish o'zi yetarli emas.** Ishlab turgan
compose'da `web` uchun volume yo'q va `Dockerfile` `COPY . .` qiladi — ya'ni
konteyner kalitni **image ichidan** o'qiydi. Host'dagi yangi fayl image qayta
qurilmaguncha ta'sir qilmaydi.

Ikki variant:

**A) 6-bosqichni kutish (tavsiya).** Faylni joyiga qo'yib qo'yasiz, keyin
6-bosqichdagi `docker compose up -d --build` bir yo'la hammasini kuchga kiritadi.
Bu holda 1.5-qadamni ham 6-bosqichdan keyin bajaring.

**B) Darhol kuchga kiritish:**

```bash
cd /opt/gloubex/backend && docker compose up -d --build web
```

Bu variant faqat serverda hali `git pull` qilinmagan bo'lsa ishlaydi (eski
compose, eski `.env` — ikkisi bir-biriga mos). Agar allaqachon tortib olgan
bo'lsangiz, A variantini tanlang.

6-bosqichdan **keyin** esa fayl `:ro` volume orqali mount qilinadi va image
ichiga umuman kirmaydi (`.dockerignore`) — o'shandan keyingi almashtirishlar
uchun rebuild kerak emas, `docker compose restart web` yetarli.

> Yangi compose'da fayl `up -d` dan **oldin** mavjud bo'lishi kerak, aks holda
> Docker o'sha yo'lda katalog yaratib qo'yadi va push notification jimgina
> o'chib qoladi.

### 1.5. Yangi kalit ishlayotganini tekshirib, eski kalitni o'chirish

Log'da FCM xatosi yo'qligini ko'ring:

```bash
docker compose logs web --tail=50 | grep -i "fcm\|firebase"
```

`FCM: FIREBASE_CREDENTIALS_PATH not set` yoki `Certificate` xatosi
**bo'lmasligi** kerak. Ishonch uchun telefonga bitta test push kelishini
tekshiring (masalan boshqa hisobdan xabar yozib).

Shundan keyin eski kalitni o'chiring:

1. https://console.cloud.google.com/iam-admin/serviceaccounts?project=gloubex-98a9b
2. `firebase-adminsdk-...@gloubex-98a9b.iam.gserviceaccount.com` ni bosing
3. **KEYS** tab
4. `b06ee5e9b95ffff7723ce10e9c2de62bc530d0ea` ID'li qatorni toping →
   o'ng tomondagi 🗑 → **DELETE**

Shundan keyin git tarixidagi va GitHub'dagi o'sha kalit qiymatsiz bo'ladi.

---

## 2-bosqich — PostgreSQL parolini almashtirish

`docker-compose.yml` dagi `POSTGRES_PASSWORD` **faqat volume birinchi marta
yaratilganda** ishlaydi. Mavjud bazada parol `ALTER USER` bilan almashtiriladi:

```bash
cd /opt/gloubex/backend
NEWPG=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
echo "Yangi PG parol: $NEWPG"     # nusxa olib qo'ying
docker compose exec -T db psql -U tejamkor_user2 -d gloubex_db -c "ALTER USER tejamkor_user2 WITH PASSWORD '$NEWPG';"
```

So'ng `.env` da **ikki joyni** yangilang (4-bosqichda hammasi birga qilinadi):
`DATABASE_URL` ichidagi parol va `POSTGRES_PASSWORD`.

---

## 3-bosqich — MinIO root parolini almashtirish

MinIO root parolini o'zgartirish uchun konteynerni yangi qiymat bilan qayta
ko'tarish kerak (root user/parol env orqali beriladi):

```bash
python3 -c "import secrets; print('MINIO_ROOT_USER=gloubex-' + secrets.token_hex(4)); print('MINIO_ROOT_PASSWORD=' + secrets.token_urlsafe(32))"
```

Chiqqan qiymatlarni `.env` ga yozasiz (4-bosqich). `.env` da bu qiymatlar
**ikki marta** ishlatiladi:

- `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD` — MinIO konteyneri uchun
- `S3_ACCESS_KEY` / `S3_SECRET_KEY` — ilova ulanishi uchun (bir xil bo'lishi kerak)

> **Diqqat:** MinIO root parolini almashtirgandan keyin bucket ichidagi
> fayllar joyida qoladi (volume o'zgarmaydi) — faqat kirish kaliti almashadi.

Meilisearch kaliti ham kerak (`MEILI_ENV=production` uchun **kamida 16 bayt**):

```bash
python3 -c "import secrets; print('MEILI_MASTER_KEY=' + secrets.token_urlsafe(32))"
```

---

## 4-bosqich — Serverdagi `.env` ni yangilash

```bash
cd /opt/gloubex/backend
cp .env .env.bak.$(date +%F)     # ehtiyot nusxa
nano .env
```

Namuna uchun `.env.example` ga qarang. Majburiy qiymatlar:

```ini
DEBUG=false
ALLOWED_HOSTS=https://gloubex.uz,https://www.gloubex.uz

# Konteyner ichidan servis nomlari bilan ulanadi, localhost bilan emas!
DATABASE_URL=postgresql+asyncpg://tejamkor_user2:<2-bosqichdagi_yangi_parol>@db:5432/gloubex_db
REDIS_URL=redis://redis:6379/0
S3_ENDPOINT_URL=http://minio:9000
MEILISEARCH_URL=http://meilisearch:7700

# Media URL'lari — bazaga shu ko'rinishda yoziladi
CDN_BASE_URL=https://gloubex.uz/gloubex-media
PUBLIC_BASE_URL=https://gloubex.uz

S3_ACCESS_KEY=<3-bosqichdagi MINIO_ROOT_USER>
S3_SECRET_KEY=<3-bosqichdagi MINIO_ROOT_PASSWORD>
MEILISEARCH_API_KEY=<MEILI_MASTER_KEY>

FIREBASE_CREDENTIALS_PATH=./firebase-credentials.json

# Sign in with Apple — identity token'ning `aud` claim'i shu ro'yxatga
# tekshiriladi. iOS ilovaning bundle ID'si bilan bir xil bo'lishi shart.
# Kodda default qiymat allaqachon shu, ya'ni bu qatorni yozmasa ham ishlaydi —
# lekin yozilsa xato yozilmasin, aks holda barcha Apple login'lari rad etiladi.
APPLE_CLIENT_IDS=com.Gloubex

# --- docker-compose uchun (ilova o'qimaydi) ---
POSTGRES_DB=gloubex_db
POSTGRES_USER=tejamkor_user2
POSTGRES_PASSWORD=<2-bosqichdagi_yangi_parol>
MINIO_ROOT_USER=<3-bosqichdagi qiymat>
MINIO_ROOT_PASSWORD=<3-bosqichdagi qiymat>
MEILI_MASTER_KEY=<3-bosqichdagi qiymat>
```

Qiymatlarni **qo'shtirnoqqa olmang** — docker compose qo'shtirnoqni qiymatning
o'zi deb qabul qiladi.

`SECRET_KEY` va `JWT_SECRET_KEY` `change-me-in-production` bo'lmasligini
tekshirib chiqing:

```bash
grep -E "^(SECRET_KEY|JWT_SECRET_KEY)=" .env
```

Agar default bo'lsa, almashtirmang deb o'ylamang — almashtirish barcha
foydalanuvchilarni tizimdan chiqaradi (JWT'lar bekor bo'ladi), lekin bajarilishi
shart:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

`.env` huquqlari:

```bash
chmod 600 .env
```

### 4.1. Endi — va faqat endi — yangi kodni serverga tortib olish

`.env` tayyor bo'lgandan **keyin** `git pull` qiling. Tartib shunday bo'lishi
majburiy: yangi `docker-compose.yml` `${POSTGRES_DB:?...}` kabi **majburiy**
o'zgaruvchilarni talab qiladi. Ular `.env` da bo'lmasa, `docker compose` faylni
o'qishning o'zida to'xtaydi — ya'ni `up` emas, hatto `ps` va `logs` ham
ishlamay qoladi.

```bash
cd /opt/gloubex/backend && git pull
```

Konfiguratsiya to'g'ri o'qilishini tekshirib oling (hech narsani ishga
tushirmaydi, faqat tekshiradi):

```bash
docker compose config -q && echo "compose konfiguratsiyasi joyida ✓"
```

Xato chiqsa, xabarda qaysi o'zgaruvchi tushib qolgani yozilgan bo'ladi — `.env`
ga qo'shib, qaytadan tekshiring. Bu bosqichda hech narsa qayta ko'tarilmaydi,
shuning uchun ilova ishlashda davom etadi.

---

## 5-bosqich — Bazadagi media URL'larni tozalash

**Avval backup:**

```bash
cd /opt/gloubex/backend
docker compose exec -T db pg_dump -U tejamkor_user2 gloubex_db | gzip > ~/gloubex-$(date +%F-%H%M).sql.gz
ls -lh ~/gloubex-*.sql.gz
```

**Keyin dry-run** (hech narsa yozmaydi, faqat ko'rsatadi):

```bash
docker compose run --rm web python scripts/normalize_media_urls.py --dry-run
```

Chiqishda har bir o'zgaradigan qatorni ko'rasiz:

```
users.avatar_url: 1 of 1 rows to rewrite
    http://168.119.250.159:9000/gloubex-media/avatars/xxx.jpg
  ->https://gloubex.uz/gloubex-media/avatars/xxx.jpg
```

Ko'rinish to'g'ri bo'lsa, haqiqiy ishga tushiring:

```bash
docker compose run --rm web python scripts/normalize_media_urls.py
```

Skript **idempotent** — ikki marta ishga tushirsangiz zarar yo'q. Agar
`CDN_BASE_URL` `http://` yoki `localhost` bo'lsa, skript yozishdan bosh tortadi
(ya'ni 4-bosqichni o'tkazib yuborsangiz o'zi to'xtaydi).

Tekshirish:

```bash
docker compose exec -T db psql -U tejamkor_user2 -d gloubex_db -c \
  "SELECT count(*) FROM listing_images WHERE image_url LIKE 'http://%';"
```

Kutilgan natija: `0`.

---

## 6-bosqich — Yangi compose bilan ko'tarish

`uploads/` endi named volume'da (`uploads_data`). Konteyner ichida eski fayllar
bo'lsa, ular yangi bo'sh volume bilan yashirinib qoladi — avval tekshiring:

```bash
docker compose exec web ls -la /app/uploads | head
```

Agar fayllar bo'lsa, ularni saqlab oling:

```bash
docker cp gloubex-backend:/app/uploads /tmp/uploads-backup
```

Endi qayta qurib ko'taring (kod 4.1 da allaqachon tortib olingan):

```bash
cd /opt/gloubex/backend
docker compose up -d --build
docker compose ps
docker compose logs -f web --tail=50
```

Log'da ko'rinishi kerak:

- `Database: postgresql+asyncpg://tejamkor_user2:***@db:5432/gloubex_db` — parol
  maskalangan holda (ochiq chiqmasligi kerak)
- `⚠️ CONFIG WARNING` xabarlari **bo'lmasligi** kerak (agar bo'lsa — 4-bosqichda
  qaysi o'zgaruvchi tushib qolganini aytadi)
- `Synced N active listings to Meilisearch` — bu startup'ni bloklamaydi, keyin keladi

Agar `/tmp/uploads-backup` da fayl bo'lsa, volume'ga qaytaring:

```bash
docker cp /tmp/uploads-backup/. gloubex-backend:/app/uploads/
```

---

## 7-bosqich — Portlarni yopish

Yangi compose barcha servisni `127.0.0.1` ga bog'laydi, ya'ni Docker endi
`0.0.0.0` ga publish qilmaydi. Lekin firewall'da ham yopib qo'yish kerak —
Docker `iptables` ni o'zi boshqarganini hisobga olib, ikki qatlam ishonchliroq.

```bash
# Hozirgi holat
sudo ufw status verbose

# Faqat shular ochiq bo'lishi kerak
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp

# Ochiq qolganlarini yopish
sudo ufw delete allow 8000/tcp 2>/dev/null
sudo ufw delete allow 9000/tcp 2>/dev/null
sudo ufw delete allow 9001/tcp 2>/dev/null
sudo ufw deny 8000/tcp
sudo ufw deny 9000/tcp
sudo ufw deny 9001/tcp
sudo ufw enable
```

Tashqi mashinadan (serverdan **emas**) tekshirish:

```bash
curl -sS -m 8 -o /dev/null -w "%{http_code}\n" http://168.119.250.159:9001/ || echo "9001 yopiq ✓"
curl -sS -m 8 -o /dev/null -w "%{http_code}\n" http://168.119.250.159:9000/ || echo "9000 yopiq ✓"
curl -sS -m 8 -o /dev/null -w "%{http_code}\n" http://168.119.250.159:8000/health || echo "8000 yopiq ✓"
```

Uchtasi ham ulanmasligi kerak (timeout yoki connection refused).

MinIO konsoli endi faqat SSH tunnel orqali:

```bash
ssh -L 9001:127.0.0.1:9001 root@168.119.250.159
# keyin brauzerda: http://127.0.0.1:9001
```

---

## 8-bosqich — nginx va TLS

Repodagi `gloubex.nginx` yangilangan: 80 → 443 redirect, HSTS,
`/gloubex-media/` uchun MinIO proxy, `/ws/chat` uchun WebSocket upgrade
(3600s timeout), `client_max_body_size 100M` (video yuklash uchun).

```bash
sudo cp /opt/gloubex/backend/gloubex.nginx /etc/nginx/sites-available/gloubex
sudo ln -sf /etc/nginx/sites-available/gloubex /etc/nginx/sites-enabled/gloubex
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
```

Sertifikat (agar hali olinmagan bo'lsa):

```bash
sudo certbot --nginx -d gloubex.uz -d www.gloubex.uz
sudo systemctl reload nginx
```

Sertifikat allaqachon bor bo'lsa, faqat reload:

```bash
sudo systemctl reload nginx
sudo certbot renew --dry-run     # avtomatik yangilanish ishlayotganini tekshirish
```

---

## 9-bosqich — Yakuniy tekshiruv

```bash
# 1. Health va TLS (ssl_verify_result 0 bo'lishi kerak)
curl -sS -o /dev/null -w "%{http_code} ssl=%{ssl_verify_result}\n" https://gloubex.uz/health

# 2. /docs yopiq (DEBUG=false ekanini tasdiqlaydi) — 404 bo'lishi kerak
curl -sS -o /dev/null -w "%{http_code}\n" https://gloubex.uz/docs

# 3. Listing javobida bitta ham http:// bo'lmasligi kerak
curl -sS "https://gloubex.uz/api/v1/listings?page=1&page_size=5" \
  | grep -o 'http://[^"]*' || echo "barcha URL https ✓"

# 4. Media haqiqatan ochilishini tekshirish (bitta rasm URL'ini olib)
curl -sS -o /dev/null -w "%{http_code}\n" "https://gloubex.uz/gloubex-media/<biror_key>.jpg"

# 5. mock auth yopiq ekanini tasdiqlash — 400 bo'lishi kerak, 200 EMAS
curl -sS -o /dev/null -w "%{http_code}\n" -X POST https://gloubex.uz/api/v1/auth/google \
  -H "Content-Type: application/json" \
  -d '{"id_token":"mock_google_1_test@gmail.com_A_B"}'
```

5-band **200 qaytarsa — darhol to'xtang**: serverda `DEBUG=true` qolgan va
autentifikatsiya chetlab o'tilishi mumkin.

### Mobil ilovada qo'lda tekshirish

TLS bypass olib tashlanganidan keyin (`main.dart`, `AndroidManifest.xml`,
`Info.plist`) quyidagilar ishlashi **shart**:

- [ ] E'lonlar ro'yxatida rasmlar ko'rinadi
- [ ] E'lon ichida rasm va video ochiladi
- [ ] Yangi e'lon yaratishda rasm/video yuklanadi
- [ ] Profil avatarini almashtirish
- [ ] Chat ochiladi va xabar keladi (WebSocket `wss://` orqali)
- [ ] Google / Apple bilan kirish
- [ ] SMS OTP keladi

Bittasi ishlamasa — sabab deyarli har doim `http://` qolgan URL yoki nginx'da
yo'q location bo'ladi. Log:

```bash
docker compose logs web --tail=100
sudo tail -50 /var/log/nginx/error.log
```

---

## Orqaga qaytarish (rollback)

```bash
cd /opt/gloubex/backend

# Kodni orqaga
git log --oneline -5
git checkout <eski_commit>

# .env ni orqaga
cp .env.bak.<sana> .env

# Bazani orqaga (faqat zarur bo'lsa — 5-bosqich URL'larni buzgan bo'lsa)
gunzip -c ~/gloubex-<sana>.sql.gz | docker compose exec -T db psql -U tejamkor_user2 -d gloubex_db

docker compose up -d --build
```

Eslatma: portlarni qayta ochish kerak emas — 7-bosqich xavfsizlik tuzatishi,
u ilovani buzmaydi.

---

## Keyingi ish uchun (bu runbook'ga kirmaydi)

`Dockerfile` `uvicorn --workers 4` bilan ishlaydi, `RateLimitMiddleware`
(`app/core/middleware.py:76`) esa in-memory `dict` ishlatadi. Ya'ni har bir
worker o'z hisobini yuritadi va haqiqiy rate limit mo'ljallanganidan **4 barobar
yuqori**. To'g'ri yechim — hisobni Redis'ga o'tkazish (Redis allaqachon ishlab
turgan va shu maqsadda compose'da qoldirilgan).
