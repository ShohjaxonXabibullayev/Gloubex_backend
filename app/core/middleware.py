import time
import logging
from collections import defaultdict

from fastapi import Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import settings
from app.core.exceptions import TooManyRequestsException

logger = logging.getLogger(__name__)


def setup_cors(app):
    """Configure CORS middleware.

    A wildcard origin and credentialed requests are mutually exclusive per the
    CORS spec — browsers reject `Access-Control-Allow-Origin: *` on a request
    carrying cookies. Starlette would happily emit that invalid combination, so
    credentials are turned off whenever the origin list is a wildcard.
    """
    origins = ["*"] if settings.DEBUG else [
        o.strip() for o in settings.ALLOWED_HOSTS.split(",") if o.strip()
    ]

    if not origins or "*" in origins:
        origins = ["*"]
        if not settings.DEBUG:
            logger.warning(
                "⚠️ CONFIG WARNING: ALLOWED_HOSTS is a wildcard in a non-debug "
                "build. Any site can call this API. Set it to an explicit "
                "comma-separated origin list (e.g. https://gloubex.uz)."
            )

    allow_credentials = "*" not in origins

    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=allow_credentials,
        allow_methods=["*"],
        allow_headers=["*"],
    )


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Log all incoming requests with timing information."""

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        await super().__call__(scope, receive, send)

    async def dispatch(self, request: Request, call_next):
        # 1. Size Limit Check (10MB)
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > 10 * 1024 * 1024:
                    return Response(
                        content="Payload Too Large. Maximum allowed size is 10MB.",
                        status_code=413
                    )
            except ValueError:
                pass

        start_time = time.time()
        response = await call_next(request)
        process_time = (time.time() - start_time) * 1000  # ms

        logger.info(
            f"{request.method} {request.url.path} "
            f"- {response.status_code} "
            f"- {process_time:.1f}ms"
        )

        # 2. Inject Security Headers
        response.headers["X-Process-Time"] = f"{process_time:.1f}ms"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Simple in-memory rate limiter.

    For production, use Redis-based rate limiting.
    """

    def __init__(self, app, requests_per_minute: int = 100):
        super().__init__(app)
        self.requests_per_minute = requests_per_minute
        self.requests: dict[str, list[float]] = defaultdict(list)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        await super().__call__(scope, receive, send)

    def _get_client_ip(self, request: Request) -> str:
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    async def dispatch(self, request: Request, call_next):
        import os
        if os.getenv("TESTING") == "true":
            return await call_next(request)

        client_ip = self._get_client_ip(request)
        path = request.url.path
        now = time.time()

        # Apply different limits depending on the route
        is_auth_limit = "/auth/send-otp" in path or "/auth/verify-otp" in path
        limit = 5 if is_auth_limit else self.requests_per_minute
        key = f"{client_ip}:{'auth' if is_auth_limit else 'general'}"

        # Clean old requests (older than 1 minute)
        self.requests[key] = [
            ts for ts in self.requests[key] if now - ts < 60
        ]

        if len(self.requests[key]) >= limit:
            from fastapi.responses import JSONResponse
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests. Please try again later."}
            )

        self.requests[key].append(now)

        response = await call_next(request)
        return response

