from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # App
    APP_NAME: str = "Gloubex"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    SECRET_KEY: str = "change-me-in-production"
    ALLOWED_HOSTS: str = "*"

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://gloubex:gloubex_secret@localhost:5432/gloubex_db"

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # JWT
    JWT_SECRET_KEY: str = "change-me-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    # OTP
    OTP_EXPIRE_SECONDS: int = 180
    OTP_MAX_ATTEMPTS: int = 3
    OTP_COOLDOWN_SECONDS: int = 300
    OTP_LENGTH: int = 6

    # SMS
    SMS_PROVIDER: str = "eskiz"
    SMS_API_URL: str = "https://notify.eskiz.uz/api"
    SMS_API_EMAIL: str = ""
    SMS_API_PASSWORD: str = ""

    # S3 Storage
    S3_ENDPOINT_URL: str = "http://localhost:9000"
    S3_ACCESS_KEY: str = "minioadmin"
    S3_SECRET_KEY: str = "minioadmin"
    S3_BUCKET_NAME: str = "gloubex-media"
    S3_REGION: str = "us-east-1"

    # CDN
    CDN_BASE_URL: str = "http://localhost:9000/gloubex-media"

    # Meilisearch
    MEILISEARCH_URL: str = "http://localhost:7700"
    MEILISEARCH_API_KEY: str = ""

    # Firebase
    FIREBASE_CREDENTIALS_PATH: Optional[str] = None
    FIREBASE_PROJECT_ID: Optional[str] = None

    # Sentry
    SENTRY_DSN: Optional[str] = None

    # Celery
    CELERY_BROKER_URL: str = "amqp://guest:guest@localhost:5672//"

    # Payment - Click
    CLICK_MERCHANT_ID: Optional[str] = None
    CLICK_SERVICE_ID: Optional[str] = None
    CLICK_SECRET_KEY: Optional[str] = None

    # Payment - Payme
    PAYME_MERCHANT_ID: Optional[str] = None
    PAYME_SECRET_KEY: Optional[str] = None

    # Commission
    PLATFORM_COMMISSION_PERCENT: float = 3.0

    # Pagination
    DEFAULT_PAGE_SIZE: int = 20
    MAX_PAGE_SIZE: int = 100

    # Image
    MAX_IMAGE_SIZE_MB: int = 10
    IMAGE_MAX_DIMENSION: int = 1200
    THUMBNAIL_DIMENSION: int = 300
    MAX_IMAGES_PER_LISTING: int = 10

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": True,
    }

    def check_env_warnings(self):
        import logging
        logger = logging.getLogger("app.config")
        # Warn about critical missing environment variables in production/development
        critical_vars = {
            "SECRET_KEY": "SECRET_KEY is at default 'change-me-in-production'.",
            "JWT_SECRET_KEY": "JWT_SECRET_KEY is at default 'change-me-in-production'.",
            "SMS_API_EMAIL": "SMS_API_EMAIL is not set. SMS OTP will not work.",
            "SMS_API_PASSWORD": "SMS_API_PASSWORD is not set. SMS OTP will not work.",
            "FIREBASE_CREDENTIALS_PATH": "FIREBASE_CREDENTIALS_PATH is not set. Push notifications are disabled.",
        }
        for var, warning in critical_vars.items():
            val = getattr(self, var)
            if not val or val == "change-me-in-production":
                logger.warning(f"⚠️ CONFIG WARNING: {warning}")


settings = Settings()
settings.check_env_warnings()
