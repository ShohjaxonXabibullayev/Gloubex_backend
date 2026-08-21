# Gloubex Backend

Serverga deploy qilish va sirlarni almashtirish uchun: **[RUNBOOK.md](RUNBOOK.md)**.
Skriptlar haqida: **[scripts/README.md](scripts/README.md)**.

## Quick Start

### 1. Start infrastructure services
```bash
docker-compose up -d
```

### 2. Create virtual environment and install dependencies
```bash
python -m venv venv
venv\Scripts\activate  # Windows
pip install -r requirements.txt
```

### 3. Setup environment variables
```bash
copy .env.example .env
# Edit .env with your settings
```

### 4. Run database migrations
```bash
alembic upgrade head
```

### 5. Start the server
```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 6. Open API docs
- Swagger: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## Infrastructure Services

| Service | URL | Credentials |
|---|---|---|
| PostgreSQL | 127.0.0.1:5432 | `POSTGRES_USER` / `POSTGRES_PASSWORD` from `.env` |
| Redis | 127.0.0.1:6379 | - |
| MinIO Console | http://127.0.0.1:9001 | `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD` from `.env` |
| MinIO API | http://127.0.0.1:9000 | same |
| Meilisearch | http://127.0.0.1:7700 | Key: `MEILI_MASTER_KEY` from `.env` |

Every service binds to `127.0.0.1` on purpose — none of them should be
reachable from the internet. Public traffic goes through nginx only
(see `gloubex.nginx`). To reach the MinIO console on the server, tunnel it:

```bash
ssh -L 9001:127.0.0.1:9001 user@server
```

## Project Structure
```
backend/
├── app/
│   ├── main.py           # FastAPI app
│   ├── config.py          # Settings
│   ├── database.py        # DB connection
│   ├── core/              # Shared utilities
│   └── modules/           # Feature modules
│       ├── auth/
│       ├── categories/
│       ├── listings/
│       ├── orders/
│       └── chat/
├── docker-compose.yml
├── requirements.txt
└── .env.example
```
