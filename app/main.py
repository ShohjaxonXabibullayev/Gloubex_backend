import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.core.middleware import (
    setup_cors,
    RequestLoggingMiddleware,
    RateLimitMiddleware,
)
from app.core.exceptions import AppException

from app.modules.auth.router import router as auth_router
from app.modules.listings.router import router as listings_router
from app.modules.categories.router import router as categories_router
from app.modules.users.router import router as users_router
from app.modules.orders.router import router as orders_router
from app.modules.chat.router import router as chat_router
from app.modules.chat.websocket import router as chat_ws_router
from app.modules.notifications.router import router as notifications_router
from app.modules.admin.router import router as admin_router
from sqladmin import Admin
from app.modules.admin.views import admin_views, admin_auth
from starlette.middleware.sessions import SessionMiddleware
from app.database import engine


# Configure logging
logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown events."""
    logger.info(f"🚀 Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    logger.info(f"   Debug mode: {settings.DEBUG}")
    logger.info(f"   Database: {settings.DATABASE_URL[:50]}...")

    # Auto-initialize database tables (create if not exist)
    try:
        from app.database import init_db
        await init_db()
        logger.info("   Database tables initialized successfully.")
    except Exception as e:
        logger.warning(f"   Database table initialization failed: {e}")

    # Initialize Sentry
    if settings.SENTRY_DSN:
        import sentry_sdk
        sentry_sdk.init(dsn=settings.SENTRY_DSN)
        logger.info("   Sentry initialized")

    # Sync Meilisearch on startup
    try:
        from app.database import async_session
        from app.modules.listings.models import Listing
        from app.core.search import search_service
        from sqlalchemy import select
        
        async with async_session() as db:
            result = await db.execute(select(Listing).where(Listing.status == "active"))
            active_listings = result.scalars().all()
            for listing in active_listings:
                await search_service.index_listing(listing)
        logger.info(f"   Synced {len(active_listings)} active listings to Meilisearch.")
    except Exception as e:
        logger.warning(f"   Failed to sync listings to Meilisearch on startup: {e}")

    # Initialize S3/MinIO bucket on startup
    try:
        from app.core.storage import storage
        import json
        bucket_name = storage.bucket_name
        try:
            storage.client.head_bucket(Bucket=bucket_name)
        except Exception:
            logger.info(f"   S3 bucket '{bucket_name}' not found. Creating bucket...")
            storage.client.create_bucket(Bucket=bucket_name)
            
        # Apply public read-only policy
        policy = {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Sid": "PublicReadGetObject",
                    "Effect": "Allow",
                    "Principal": "*",
                    "Action": ["s3:GetObject"],
                    "Resource": [f"arn:aws:s3:::{bucket_name}/*"]
                }
            ]
        }
        storage.client.put_bucket_policy(Bucket=bucket_name, Policy=json.dumps(policy))
        logger.info(f"   S3 bucket '{bucket_name}' initialized and policy set.")
    except Exception as e:
        logger.warning(f"   Failed to initialize S3/MinIO bucket on startup: {e}")

    yield

    logger.info(f"👋 Shutting down {settings.APP_NAME}")


# Create FastAPI app
app = FastAPI(
    title=settings.APP_NAME,
    description=(
        "Gloubex.com — Global AI Super App. "
        "Marketplace API for buying and selling products."
    ),
    version=settings.APP_VERSION,
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
    lifespan=lifespan,
)

# Middleware
setup_cors(app)
app.add_middleware(SessionMiddleware, secret_key=settings.SECRET_KEY)
app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(RateLimitMiddleware, requests_per_minute=100)

# Serve local uploads as static files
# Trigger reload for new env configuration
os.makedirs("uploads", exist_ok=True)
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

# Initialize Admin Panel (SQLAdmin)
admin = Admin(app, engine, authentication_backend=admin_auth)
for view in admin_views:
    admin.add_view(view)



# Global exception handler
@app.exception_handler(AppException)
async def app_exception_handler(request: Request, exc: AppException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "message": exc.detail,
            "error_code": exc.error_code,
        },
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "message": "Internal server error",
            "error_code": "INTERNAL_ERROR",
        },
    )


# Register routers
app.include_router(auth_router, prefix="/api/v1")
app.include_router(listings_router, prefix="/api/v1")
app.include_router(categories_router, prefix="/api/v1")
app.include_router(users_router, prefix="/api/v1")
app.include_router(orders_router, prefix="/api/v1")
app.include_router(chat_router, prefix="/api/v1")
app.include_router(chat_ws_router)
app.include_router(notifications_router, prefix="/api/v1")
app.include_router(admin_router, prefix="/api/v1")


@app.get("/gloubex-media/{filename:path}", tags=["Media"])
async def serve_media(filename: str):
    """Proxy requests to MinIO/S3 storage client."""
    from app.core.storage import storage
    from fastapi.responses import StreamingResponse, FileResponse
    from app.core.exceptions import NotFoundException
    
    # Try local fallback first
    local_path = os.path.join("uploads", filename)
    if os.path.exists(local_path):
        return FileResponse(local_path)

    try:
        # Get object from MinIO/S3
        response = storage.client.get_object(
            Bucket=storage.bucket_name,
            Key=filename,
        )
        content_type = response.get("ContentType", "application/octet-stream")
        
        from fastapi.responses import Response
        content = response["Body"].read()
        return Response(
            content=content,
            media_type=content_type,
            headers={
                "Content-Length": str(len(content)),
                "Cache-Control": "public, max-age=31536000, immutable",
            }
        )
    except Exception as e:
        logger.error(f"Failed to serve media file {filename}: {e}")
        # Try local fallback as secondary
        if os.path.exists(local_path):
            return FileResponse(local_path)
        raise NotFoundException("File not found")


# Health check
@app.get("/health", tags=["System"])
async def health_check():
    """Health check endpoint for monitoring."""
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
    }


@app.get("/", tags=["System"])
async def root():
    """Root endpoint — API information."""
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "description": "Everything. Everywhere. One AI.",
        "docs": "/docs" if settings.DEBUG else "Disabled in production",
    }
