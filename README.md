# Gloubex Backend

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
| PostgreSQL | localhost:5432 | gloubex / gloubex_secret |
| Redis | localhost:6379 | - |
| MinIO Console | http://localhost:9001 | minioadmin / minioadmin |
| MinIO API | http://localhost:9000 | minioadmin / minioadmin |
| Meilisearch | http://localhost:7700 | Key: gloubex-search-key |
| RabbitMQ | http://localhost:15672 | guest / guest |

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
