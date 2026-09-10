import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, HTMLResponse, PlainTextResponse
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
from app.modules.listings.search_router import router as search_router
from app.modules.categories.router import router as categories_router
from app.modules.users.router import router as users_router
from app.modules.orders.router import router as orders_router
from app.modules.chat.router import router as chat_router
from app.modules.chat.websocket import router as chat_ws_router
from app.modules.notifications.router import router as notifications_router
from app.modules.admin.router import router as admin_router
from app.modules.banners.router import router as banners_router
from sqladmin import Admin
from app.modules.admin.views import admin_views, admin_auth, AdminActionBlocked
from starlette.middleware.sessions import SessionMiddleware
from app.database import engine


# Configure logging
logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# How many listings go into one Meilisearch add_documents call.
MEILI_SYNC_BATCH_SIZE = 500


async def _sync_meilisearch():
    """Push every active listing into Meilisearch, in batches.

    Runs as a background task so startup is not blocked. Failures are logged
    and swallowed: search falls back to the database when the index is stale.
    """
    try:
        from sqlalchemy import select

        from app.core.search import search_service
        from app.database import async_session
        from app.modules.listings.models import Listing

        if not search_service.is_available:
            logger.warning("   Meilisearch unavailable — skipping startup sync.")
            return

        synced = 0
        async with async_session() as db:
            result = await db.stream_scalars(
                select(Listing).where(Listing.status == "active")
            )
            batch = []
            async for listing in result:
                batch.append(listing)
                if len(batch) >= MEILI_SYNC_BATCH_SIZE:
                    synced += await search_service.index_listings_bulk(batch)
                    batch = []
            if batch:
                synced += await search_service.index_listings_bulk(batch)

        logger.info(f"   Synced {synced} active listings to Meilisearch.")
    except Exception as e:
        logger.warning(f"   Failed to sync listings to Meilisearch on startup: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown events."""
    logger.info(f"🚀 Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    logger.info(f"   Debug mode: {settings.DEBUG}")
    logger.info(f"   Database: {settings.masked_database_url}")

    # Auto-initialize database tables (create if not exist)
    try:
        from app.database import init_db
        await init_db()
        logger.info("   Database tables initialized successfully.")
    except Exception as e:
        logger.warning(f"   Database table initialization failed: {e}")

    try:
        from app.modules.categories.seed import seed_categories
        await seed_categories()
        logger.info("   Categories checked/seeded successfully.")
    except Exception as e:
        logger.warning(f"   Category seeding failed: {e}")

    # Initialize Sentry
    if settings.SENTRY_DSN:
        import sentry_sdk
        sentry_sdk.init(dsn=settings.SENTRY_DSN)
        logger.info("   Sentry initialized")

    # Sync Meilisearch in the background. This walks every active listing, so
    # doing it inline would make deploys slower as the catalogue grows — and a
    # search outage should not keep the API from accepting traffic.
    # Hold a reference: a bare create_task() can be garbage collected mid-run.
    meili_sync_task = asyncio.create_task(_sync_meilisearch())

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
    if not meili_sync_task.done():
        meili_sync_task.cancel()


# OpenAPI Documentation Tags Metadata
tags_metadata = [
    {
        "name": "Authentication",
        "description": "User registration (Phone/Email), JWT authentication, OAuth2 (Apple & Google), token refresh, and password management.",
    },
    {
        "name": "Users",
        "description": "User profile management, avatar uploads, seller ratings, public user profiles, and account lifecycle.",
    },
    {
        "name": "Listings",
        "description": "Product catalogue management — create, edit, filter by categories/price/city, favorites, and multi-image uploads.",
    },
    {
        "name": "Search",
        "description": "Ultra-fast typo-tolerant full-text search powered by Meilisearch with faceted filtering and ranking.",
    },
    {
        "name": "Categories",
        "description": "Hierarchical marketplace categories tree and taxonomy lookup.",
    },
    {
        "name": "Chat",
        "description": "Direct peer-to-peer real-time messaging, conversation threads, and message history.",
    },
    {
        "name": "Wallet & Payments",
        "description": "Orders, escrow balance, transaction histories, and seller payout/withdrawal requests.",
    },
    {
        "name": "Notifications",
        "description": "Push notification management and alerts powered by Firebase Cloud Messaging (FCM).",
    },
    {
        "name": "Banners",
        "description": "Promotional banners and campaigns featured on mobile home feeds.",
    },
    {
        "name": "Media",
        "description": "S3/MinIO cloud object storage proxy and local media streaming with CDN caching headers.",
    },
    {
        "name": "System",
        "description": "Health checks, API runtime metadata, and infrastructure monitoring probes.",
    },
    {
        "name": "Legal",
        "description": "Official Privacy Policy, Terms of Service, and compliance documentation.",
    },
    {
        "name": "Admin",
        "description": "Administrative metrics, moderation controls, and system operations.",
    },
]

# Create FastAPI app
app = FastAPI(
    title=settings.APP_NAME,
    description=(
        "## Gloubex.com — Global AI Super App & Marketplace Backend API\n\n"
        "High-performance, asynchronous REST & WebSocket API powering the Gloubex ecosystem.\n\n"
        "### Key Architecture Features:\n"
        "- **Framework**: FastAPI (Async Python 3.11+)\n"
        "- **Database**: PostgreSQL 16 with Async SQLAlchemy 2.0 & Alembic\n"
        "- **Search**: Meilisearch full-text search engine with typo-tolerance\n"
        "- **Cache & Pub/Sub**: Redis 7\n"
        "- **Storage**: S3-compatible cloud object storage (MinIO)\n"
        "- **Realtime**: WebSockets for instant chat\n"
        "- **Observability**: Sentry error tracking & structured request logging\n"
    ),
    version=settings.APP_VERSION,
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
    openapi_url="/openapi.json" if settings.DEBUG else None,
    openapi_tags=tags_metadata,
    contact={
        "name": "Gloubex Engineering",
        "url": "https://gloubex.uz",
        "email": "support@gloubex.uz",
    },
    license_info={
        "name": "Proprietary / All Rights Reserved",
    },
    swagger_ui_parameters={
        "defaultModelsExpandDepth": -1,
        "docExpansion": "list",
        "filter": True,
        "syntaxHighlight.theme": "monokai",
    },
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


# SQLAdmin's delete button drops the raw HTTP response body into a JS alert().
# Its built-in handler renders the full error.html page, so a guard that raised
# a plain HTTPException would alert HTML source at the operator. Register a
# plain-text handler for AdminActionBlocked (raised by UserAdmin.delete_model
# when blocking self / super_admin deletes) so the alert shows just the message.
# The dict is mutated directly — the same way SQLAdmin installs its own handler.
async def _admin_action_blocked_handler(
    request: Request, exc: AdminActionBlocked
) -> PlainTextResponse:
    return PlainTextResponse(exc.message, status_code=400)


admin.admin.exception_handlers[AdminActionBlocked] = _admin_action_blocked_handler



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
app.include_router(search_router, prefix="/api/v1")
app.include_router(categories_router, prefix="/api/v1")
app.include_router(users_router, prefix="/api/v1")
app.include_router(orders_router, prefix="/api/v1")
app.include_router(chat_router, prefix="/api/v1")
app.include_router(chat_ws_router)
app.include_router(notifications_router, prefix="/api/v1")
app.include_router(admin_router, prefix="/api/v1")
app.include_router(banners_router, prefix="/api/v1")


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


@app.get("/privacy-policy", response_class=HTMLResponse, tags=["Legal"])
@app.get("/privacy", response_class=HTMLResponse, tags=["Legal"])
async def privacy_policy():
    """Serve official Privacy Policy for Gloubex (Google Play compliant)."""
    return """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Privacy Policy - Gloubex</title>
    <style>
        :root {
            --primary: #4F46E5;
            --text-dark: #1F2937;
            --text-muted: #4B5563;
            --bg-light: #F9FAFB;
            --card-bg: #FFFFFF;
            --border: #E5E7EB;
        }
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            line-height: 1.6;
            color: var(--text-dark);
            background-color: var(--bg-light);
            margin: 0;
            padding: 0;
        }
        .header {
            background: linear-gradient(135deg, #4F46E5 0%, #7C3AED 100%);
            color: white;
            padding: 40px 20px;
            text-align: center;
        }
        .header h1 {
            margin: 0;
            font-size: 2.2rem;
            font-weight: 800;
        }
        .header p {
            margin-top: 10px;
            opacity: 0.9;
            font-size: 1rem;
        }
        .container {
            max-width: 860px;
            margin: -30px auto 50px auto;
            padding: 0 20px;
        }
        .content-card {
            background: var(--card-bg);
            border-radius: 16px;
            padding: 40px;
            box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.05);
            border: 1px solid var(--border);
        }
        h2 {
            color: var(--primary);
            font-size: 1.4rem;
            margin-top: 30px;
            margin-bottom: 12px;
            padding-bottom: 6px;
            border-bottom: 2px solid #EEF2FF;
        }
        p, li {
            color: var(--text-muted);
            font-size: 1.02rem;
        }
        ul {
            padding-left: 20px;
        }
        li {
            margin-bottom: 8px;
        }
        .contact-box {
            background: #F3F4F6;
            border-left: 4px solid var(--primary);
            padding: 16px 20px;
            border-radius: 8px;
            margin-top: 30px;
        }
        .footer {
            text-align: center;
            padding: 30px 20px;
            color: #9CA3AF;
            font-size: 0.9rem;
        }
    </style>
</head>
<body>

    <div class="header">
        <h1>Gloubex - Privacy Policy</h1>
        <p>Last updated: July 28, 2026</p>
    </div>

    <div class="container">
        <div class="content-card">
            <p>Welcome to <strong>Gloubex</strong>. We respect your privacy and are committed to protecting the personal data of our users. This Privacy Policy explains how we collect, use, disclose, and safeguard your information when you use our mobile application and related services.</p>

            <h2>1. Information We Collect</h2>
            <p>We collect information to provide better services to all our users. The types of information we collect include:</p>
            <ul>
                <li><strong>Account Information:</strong> When you register, we collect your phone number, first name, last name, and optional profile picture/avatar.</li>
                <li><strong>Listing Data & Media:</strong> Information about items you offer or search for, including titles, descriptions, prices, location, and photos uploaded to our cloud storage.</li>
                <li><strong>Location Data:</strong> With your permission, we collect precise or approximate location data (city, region, coordinates) to help you discover local marketplace listings and sort products by distance.</li>
                <li><strong>Usage & Device Information:</strong> Device model, operating system version, unique device identifiers, and push notification tokens (Firebase Cloud Messaging).</li>
                <li><strong>Chat & Communication:</strong> Messages exchanged between buyers and sellers within the app for trade negotiations.</li>
            </ul>

            <h2>2. How We Use Your Information</h2>
            <p>We use the collected information for the following purposes:</p>
            <ul>
                <li>To create and manage user accounts and provide marketplace authentication.</li>
                <li>To enable posting, browsing, searching, and managing buy/sell listings.</li>
                <li>To display buyer/seller contact details (such as contact phone numbers) to facilitate direct trades.</li>
                <li>To deliver instant chat messages and push notifications regarding your listings or account activities.</li>
                <li>To detect, prevent, and address technical issues, fraud, or policy violations.</li>
            </ul>

            <h2>3. Data Sharing & Protection</h2>
            <p>We do not sell, rent, or trade your personal information to third parties. We share data only in the following limited circumstances:</p>
            <ul>
                <li><strong>Public Marketplace View:</strong> Information included in public listings (title, photo, price, city, phone number) is visible to other registered users of Gloubex.</li>
                <li><strong>Service Providers:</strong> Secure infrastructure providers (Firebase Cloud Messaging for push alerts, Google Maps for location rendering, MinIO/S3 for media hosting).</li>
                <li><strong>Legal Requirements:</strong> If required by law, subpoena, or government request to protect rights, property, or safety.</li>
            </ul>

            <h2>4. Data Retention & Account Deletion</h2>
            <p>We retain your personal data for as long as your account remains active or as needed to provide our services. You have the right to request deletion of your account and associated personal data at any time.</p>
            <p>To request data or account deletion, you may use the in-app delete option under <em>Profile &gt; Account Settings</em> or contact our privacy support team at <strong>support@gloubex.uz</strong>.</p>

            <h2>5. Children's Privacy</h2>
            <p>Gloubex is not intended for use by children under the age of 13. We do not knowingly collect personal data from children under 13. If we become aware that a child under 13 has provided us with personal information, we take immediate steps to delete such data.</p>

            <h2>6. Security</h2>
            <p>We implement industry-standard administrative, technical, and physical security measures, including SSL/TLS encryption in transit and secure database storage, to protect your personal data against unauthorized access, loss, or alteration.</p>

            <h2>7. Changes to This Privacy Policy</h2>
            <p>We may update our Privacy Policy from time to time. We will notify you of any changes by posting the new Privacy Policy on this page and updating the "Last updated" date.</p>

            <div class="contact-box">
                <strong style="color: var(--text-dark);">Contact Us</strong><br>
                If you have any questions or suggestions about our Privacy Policy, do not hesitate to contact us:<br>
                Email: <strong>support@gloubex.uz</strong><br>
                Developer: <strong>Shohjaxon Xabibullayev</strong><br>
                Website: <a href="https://gloubex.uz" style="color: var(--primary);">https://gloubex.uz</a>
            </div>
        </div>
    </div>

    <div class="footer">
        &copy; 2026 Gloubex. All rights reserved.
    </div>

</body>
</html>"""


@app.get("/", tags=["System"])
async def root():
    """Root endpoint — API information."""
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "description": "Everything. Everywhere. One AI.",
        "docs": "/docs" if settings.DEBUG else "Disabled in production",
    }

