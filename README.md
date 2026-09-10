# Gloubex Backend — Global AI Super App & Marketplace API

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.11+" />
  <img src="https://img.shields.io/badge/FastAPI-0.115+-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/PostgreSQL-16-4169E1?style=for-the-badge&logo=postgresql&logoColor=white" alt="PostgreSQL 16" />
  <img src="https://img.shields.io/badge/Redis-7.0-DC382D?style=for-the-badge&logo=redis&logoColor=white" alt="Redis 7" />
  <img src="https://img.shields.io/badge/Meilisearch-0.34-FF5B5B?style=for-the-badge&logo=meilisearch&logoColor=white" alt="Meilisearch" />
  <img src="https://img.shields.io/badge/Docker-Ready-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker" />
  <img src="https://img.shields.io/badge/CI%2FCD-GitHub_Actions-2088FF?style=for-the-badge&logo=githubactions&logoColor=white" alt="GitHub Actions" />
</p>

> *"Everything. Everywhere. One AI."* — Scalable, fully-asynchronous REST & WebSocket backend driving the Gloubex ecosystem.

---

## 📑 Table of Contents

- [System Architecture](#-system-architecture)
- [Key Technical Highlights](#-key-technical-highlights)
- [Module Breakdown](#-module-breakdown)
- [Getting Started](#-getting-started)
  - [Prerequisites](#prerequisites)
  - [Step-by-Step Setup](#step-by-step-setup)
- [Testing & Quality Assurance](#-testing--quality-assurance)
- [API Documentation & Postman](#-api-documentation--postman)
- [Production Deployment](#-production-deployment)
- [Project Layout](#-project-layout)
- [Author & License](#-author--license)

---

## 🏛 System Architecture

The Gloubex backend is engineered with an **asynchronous-first** architecture pattern, decoupling heavy operations into background tasks and leveraging specialized storage engines for optimal throughput:

```mermaid
flowchart TD
    subgraph Clients["📱 Client Layer"]
        Mobile["Flutter Mobile App (iOS / Android)"]
        AdminWeb["Backoffice Web (SQLAdmin)"]
    end

    subgraph Gateway["🛡️ Gateway & Security"]
        Nginx["Nginx Reverse Proxy + TLS Termination"]
    end

    subgraph CoreApp["⚡ FastAPI Core Application"]
        Router["FastAPI Routers (v1)"]
        AuthMod["Auth & OAuth (JWT, Apple, Google)"]
        ListingMod["Listings & Catalogue"]
        ChatMod["Real-time WebSocket & Chat"]
        SearchMod["Search Engine Proxy"]
        StorageMod["Media & S3 Proxy"]
    end

    subgraph DataLayer["💾 Persistence & Cache Layer"]
        PG[("PostgreSQL 16\n(Async SQLAlchemy 2.0)")]
        Redis[("Redis 7\n(Sessions & Rate Limiting)")]
        Meili[("Meilisearch\n(Typo-Tolerant Full-text)")]
        MinIO[("MinIO / AWS S3\n(Object Storage for Media)")]
    end

    Mobile -->|HTTPS / WSS| Nginx
    AdminWeb -->|HTTPS| Nginx
    Nginx -->|Reverse Proxy| Router

    Router --> AuthMod
    Router --> ListingMod
    Router --> ChatMod
    Router --> SearchMod
    Router --> StorageMod

    AuthMod --> PG
    AuthMod --> Redis
    ListingMod --> PG
    ListingMod -.->|Background Sync| Meili
    SearchMod --> Meili
    ChatMod --> PG
    ChatMod --> Redis
    StorageMod --> MinIO
```

---

## 🚀 Key Technical Highlights

1. **Async-First Python Stack:** Built with `FastAPI` and `SQLAlchemy 2.0` on `asyncpg`, handling concurrent database sessions without blocking the event loop.
2. **Lightning-Fast Search:** Integrated with **Meilisearch** for sub-50ms typo-tolerant search across millions of listings, synchronized seamlessly in the background on startup.
3. **Cloud-Native Media Management:** S3-compatible MinIO integration with automated bucket initialization, strict ACLs, and streaming media proxy fallback.
4. **Resilient Real-time Chat:** Low-latency bidirectional WebSocket communication for buyer-seller negotiations with message persistence and push notifications (FCM).
5. **Zero Data-Loss & Security:**
   - Apple Sign-in with strict cryptographic nonce and identity token verification.
   - Guarded SQLAdmin backoffice with deletion barriers preventing accidental cascade drops.
   - Dual-tier rate limiting protecting public endpoints from abuse.

---

## 🧩 Module Breakdown

| Module | Prefix | Responsibility |
|---|---|---|
| **Auth** | `/api/v1/auth` | User registration (Phone/Email), JWT rotation, Apple & Google OAuth, OTP verification |
| **Users** | `/api/v1/users` | Profile attributes, avatars, user ratings, stats counters, account lifecycle |
| **Listings** | `/api/v1/listings` | Product catalogue CRUD, multi-image attachments, favorites, faceted filters |
| **Search** | `/api/v1/search` | Full-text query dispatching, pagination, city/category facets via Meilisearch |
| **Categories** | `/api/v1/categories` | Nested category taxonomies, icons, subcategory hierarchy |
| **Chat** | `/api/v1/conversations` | Conversation threads, message histories, user blocking, report actions |
| **Realtime** | `/ws/chat/{id}` | WebSockets for live peer-to-peer chat delivery |
| **Wallet & Orders**| `/api/v1/orders` | Escrow balances, marketplace orders, and seller payout workflows |
| **Notifications** | `/api/v1/notifications`| Firebase Cloud Messaging (FCM) device registry and inbox |
| **Media** | `/gloubex-media` | Secure S3/MinIO cloud media streaming with CDN caching headers |
| **System** | `/health`, `/` | Liveness probes, version metadata, and legal terms |

---

## 🛠 Getting Started

### Prerequisites
- **Python**: 3.11 or higher
- **Docker & Docker Compose**: latest stable version
- **Git**

### Step-by-Step Setup

#### 1. Clone the repository
```bash
git clone https://github.com/ShohjaxonXabibullayev/Gloubex_backend.git
cd Gloubex_backend
```

#### 2. Start Infrastructure Services (Docker)
Launch PostgreSQL, Redis, MinIO, and Meilisearch with one command:
```bash
docker compose up -d
```

| Service | Host Port | Web Console |
|---|---|---|
| **PostgreSQL 16** | `127.0.0.1:5432` | — |
| **Redis 7** | `127.0.0.1:6379` | — |
| **Meilisearch** | `127.0.0.1:7700` | — |
| **MinIO Object Store** | `127.0.0.1:9000` (API) | `http://127.0.0.1:9001` (Console) |

#### 3. Set Up Python Environment
```bash
# Create and activate virtual environment
python -m venv venv

# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

# Install locked dependencies
pip install --upgrade pip
pip install -r requirements.txt
```

#### 4. Configure Environment Variables
```bash
cp .env.example .env
# Open .env and customize secrets (DATABASE_URL, SECRET_KEY, MEILI_MASTER_KEY, etc.)
```

#### 5. Run Database Migrations
```bash
alembic upgrade head
```

#### 6. Start the Development Server
```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
API is now alive at: `http://localhost:8000`

---

## 🧪 Testing & Quality Assurance

The test suite runs against an isolated, lightning-fast in-memory SQLite database (`aiosqlite`) with zero network dependencies.

```bash
# Run all unit and integration tests
pytest -v

# Run with duration profiling
pytest --durations=10

# Check code quality and style with Ruff
ruff check .
```

### Continuous Integration (CI)
Every commit and pull request triggers our **GitHub Actions CI/CD Pipeline** (`.github/workflows/ci.yml`):
- ✅ **Code Quality**: Ruff linting & formatting inspection.
- ✅ **Automated Testing**: Complete Pytest test suite execution.
- ✅ **Container Integrity**: Verification of Dockerfile build.

---

## 📖 API Documentation & Postman

Once the server is running in `DEBUG=true` mode:
- **Interactive Swagger UI**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **Alternative ReDoc UI**: [http://localhost:8000/redoc](http://localhost:8000/redoc)

### 🚀 Ready-to-Use Postman Collection
A complete Postman collection with **automated JWT token extraction and variables** is located at:
📁 **[`docs/postman/`](docs/postman/)**
- [`Gloubex_API_Collection.json`](docs/postman/Gloubex_API_Collection.json)
- [`Gloubex_Local.postman_environment.json`](docs/postman/Gloubex_Local.postman_environment.json)

*Check [`docs/postman/README.md`](docs/postman/README.md) for 1-click import instructions.*

---

## 🚢 Production Deployment

For bare-metal or VPS production deployment, follow the enterprise runbook:
👉 **[RUNBOOK.md](RUNBOOK.md)**

It covers:
- Systemd service units & auto-restart policies
- Nginx reverse proxy configuration (`gloubex.nginx`) with Let's Encrypt SSL
- Secret rotations and database backups
- Log rotation and resource monitoring

---

## 📂 Project Layout

```
Gloubex_backend/
├── .github/
│   └── workflows/
│       └── ci.yml               # Automated CI/CD GitHub Actions
├── app/
│   ├── main.py                  # FastAPI Application Factory & Lifespan
│   ├── config.py                # Pydantic Settings & Environment parsing
│   ├── database.py              # Async SQLAlchemy Engine & Session Maker
│   ├── core/                    # Shared Cross-Cutting Utilities
│   │   ├── exceptions.py        # Global Exception handlers
│   │   ├── middleware.py        # Logging, CORS, & Rate Limiting
│   │   ├── search.py            # Meilisearch client wrapper
│   │   └── storage.py           # S3/MinIO storage interface
│   └── modules/                 # Domain Feature Modules
│       ├── auth/                # Security, JWT, Apple/Google Providers
│       ├── users/               # Profiles, Stats, & Ratings
│       ├── listings/            # Marketplace Products & Images
│       ├── categories/          # Hierarchical Taxonomies
│       ├── chat/                # Threads & WebSockets
│       ├── orders/              # Transactions & Escrow
│       └── notifications/       # Firebase Cloud Messaging (FCM)
├── docs/
│   └── postman/                 # Postman Collection & Environment
├── migrations/                  # Alembic DB Version Migrations
├── tests/                       # Pytest Suite (Async Client + SQLite)
├── docker-compose.yml           # Local Infrastructure Stack
├── Dockerfile                   # Multi-worker Production Container
├── pyproject.toml               # Ruff & Pytest Central Configuration
├── requirements.txt             # Pinned Dependencies
├── RUNBOOK.md                   # Production Ops Guide
└── README.md                    # Project Documentation
```

---

## 👨‍💻 Author & Contact

**Shohjaxon Xabibullayev** — *Lead Software Engineer / Architect*
- **GitHub**: [@ShohjaxonXabibullayev](https://github.com/ShohjaxonXabibullayev)
- **Website**: [gloubex.uz](https://gloubex.uz)
- **Email**: [support@gloubex.uz](mailto:support@gloubex.uz)

---
<p align="center">
  <sub>Gloubex Platform &copy; 2026. Built with precision and passion.</sub>
</p>
