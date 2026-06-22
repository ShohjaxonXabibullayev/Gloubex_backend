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

# Import routers
from app.modules.auth.router import router as auth_router
from app.modules.listings.router import router as listings_router
from app.modules.categories.router import router as categories_router
from app.modules.users.router import router as users_router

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
app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(RateLimitMiddleware, requests_per_minute=100)

# Serve local uploads as static files
# Trigger reload for new env configuration
os.makedirs("uploads", exist_ok=True)
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")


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
