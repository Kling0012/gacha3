"""
FastAPI application entry point.
"""
import asyncio
import logging
from fastapi import Depends, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.middleware.base import BaseHTTPMiddleware
from contextlib import asynccontextmanager
from sqlalchemy import text
from sqlalchemy.exc import TimeoutError as SATimeoutError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db, init_db
from app.middleware.rate_limit import RateLimitMiddleware  # Login rate limiting
from app.middleware.nul_char import RejectNulMiddleware

# Configure logging
logging.basicConfig(level=logging.INFO if not settings.DEBUG else logging.DEBUG)
logger = logging.getLogger(__name__)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """
    Add security headers to all responses.
    Addresses security assessment findings for missing security headers.
    """
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)

        # Content Security Policy - prevent XSS attacks
        if "content-security-policy" not in response.headers:
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; "
                "script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
                "style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data: blob:; "
                "font-src 'self'; "
                "connect-src 'self'; "
                "frame-ancestors 'none';"
            )

        # HTTP Strict Transport Security - enforce HTTPS
        if settings.ENVIRONMENT == "production":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains; preload"

        # Prevent MIME type sniffing
        response.headers["X-Content-Type-Options"] = "nosniff"

        # Prevent clickjacking
        response.headers["X-Frame-Options"] = "DENY"

        # XSS Protection (legacy browsers)
        response.headers["X-XSS-Protection"] = "1; mode=block"

        # Referrer Policy
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

        # Permissions Policy (formerly Feature Policy)
        response.headers["Permissions-Policy"] = (
            "accelerometer=(), camera=(), geolocation=(), gyroscope=(), "
            "magnetometer=(), microphone=(), payment=(), usb=()"
        )

        # Cache control for sensitive endpoints
        # メンバー分の ZIP（#387）は URL が .zip で終わり、CDN が拡張子で溜めてログインなしの人にも返すため、断る応答も含めて保存させない
        # 端末の受け取りリンクの発行（#389）と受け取りの口も同じ。受け取りの口はファイルの 200（再生の続きの取得）と、
        # 口が自分で決めた物（配信者のアイコン）だけ今まで通りにする
        p = request.url.path
        receive = p.startswith(("/api/dl/", "/api/download/", "/api/s/")) and "cache-control" not in response.headers and not (
            "/file/" in p and response.status_code < 400)
        if p.startswith(("/api/auth", "/api/local-links")) or p.endswith("/prizes.zip") or receive:
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
            response.headers["Pragma"] = "no-cache"

        return response


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events."""
    # Startup
    logger.info("Starting up...")
    from app.database import pool_budget_warning
    _warn = pool_budget_warning()
    if _warn:
        logger.warning(_warn)
    # Database tables will be created by Alembic migrations
    # サイト管理で入れた秘密の設定（Discord のトークンなど）を読み、数秒おきに読み直す
    from app.services import site_secrets
    secrets_task = asyncio.create_task(site_secrets.refresh_loop())
    # 期限の切れたログインなしの受け取りリンクの中身を消す（#389）
    from app.services import guest_links
    guest_task = asyncio.create_task(guest_links.cleanup_loop())
    yield
    secrets_task.cancel()
    guest_task.cancel()
    # Shutdown
    logger.info("Shutting down...")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

class JsonGZipMiddleware:
    """API の JSON だけ gzip する（2026-11-22 軽量化）。景品ファイルの配信（/api/download/ の下、info と履歴以外）と
    配信者のメンバー分の ZIP（…/prizes.zip、#387）は、大きい zip・画像を縮めようとせず、続きからの取得も壊さないよう、そのまま流す。"""

    def __init__(self, app):
        from starlette.middleware.gzip import GZipMiddleware
        self.app = app
        self.gzip = GZipMiddleware(app, minimum_size=1024, compresslevel=5)

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "") if scope.get("type") == "http" else ""
        if path.startswith("/api/") and not path.endswith("/prizes.zip") and not (
            path.startswith("/api/download/") and not path.endswith(("/info", "/gacha-history", "/gacha-history/rolls"))
        ):
            await self.gzip(scope, receive, send)
        else:
            await self.app(scope, receive, send)


# Security headers middleware
app.add_middleware(SecurityHeadersMiddleware)

# JSON の gzip（いちばん外側に近い所で縮める）
app.add_middleware(JsonGZipMiddleware)

# Rate limiting middleware for auth endpoints
app.add_middleware(RateLimitMiddleware)

# URL の NUL 文字は DB に問い合わせる前に断る（#519）
app.add_middleware(RejectNulMiddleware)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============== Global Exception Handlers ==============

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Handle validation errors with a consistent response format."""
    errors = []
    for error in exc.errors():
        errors.append({
            "field": ".".join(str(loc) for loc in error["loc"]),
            "message": error["msg"],
            "type": error["type"],
        })
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "detail": "バリデーションエラーが発生しました",
            "errors": errors,
        },
    )


@app.exception_handler(SATimeoutError)
async def pool_timeout_handler(request: Request, exc: SATimeoutError):
    """DB の接続の枠が尽きた（#169）。接続を取る前なので、この要求では何も書いていない。少し待ってもう一度、と返す。"""
    logger.warning("DB pool exhausted: %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": "混み合っています。少し待ってからもう一度お試しください"},
        headers={"Retry-After": "5"},
    )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Handle unexpected exceptions with a consistent response format."""
    logger.error(f"Unhandled exception: {exc}", exc_info=True)

    # Don't expose internal error details in production
    if settings.ENVIRONMENT == "production":
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "detail": "サーバー内部エラーが発生しました",
            },
        )
    else:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "detail": str(exc),
                "type": type(exc).__name__,
            },
        )


# Health check endpoint
@app.get("/api/health")
async def health_check(db: AsyncSession = Depends(get_db)):
    """Health check endpoint."""
    database_status = "ok"
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        database_status = "unavailable"

    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "database": database_status,
    }


# Include routers
from app.routers import auth, projects, files, gacha, download, targets, tags, admin, my_links, receive_links, local_links, short_links, discord_bot, listeners, dashboard, public, draws, watch, plan, account, passkeys, oauth, billing, design, cards, metrics, legal, schedule
from app.routers.auth import get_current_super_admin, get_super_admin_or_404

app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(projects.history_router, prefix="/api", tags=["projects"])
app.include_router(projects.router, prefix="/api/projects", tags=["projects"])
app.include_router(files.router, prefix="/api", tags=["files"])
app.include_router(gacha.router, prefix="/api", tags=["gacha"])
app.include_router(tags.router, prefix="/api", tags=["tags"])
app.include_router(targets.router, prefix="/api", tags=["targets"])
app.include_router(listeners.router, prefix="/api", tags=["listeners"])
app.include_router(dashboard.router, prefix="/api", tags=["dashboard"])
app.include_router(public.router, prefix="/api/public", tags=["public"])
app.include_router(download.router, prefix="/api/download", tags=["download"])
app.include_router(my_links.router, prefix="/api/my-links", tags=["my-links"])
app.include_router(receive_links.router, prefix="/api/me/receive-links", tags=["receive-links"])
app.include_router(local_links.router, prefix="/api/local-links", tags=["local-links"])
app.include_router(short_links.router, prefix="/api/s", tags=["short-links"])
app.include_router(discord_bot.router, prefix="/api", tags=["discord"])
app.include_router(draws.router, prefix="/api", tags=["draws"])
app.include_router(watch.router, prefix="/api", tags=["watch"])
app.include_router(plan.router, prefix="/api", tags=["plan"])
app.include_router(legal.router, prefix="/api", tags=["legal"])
# メール確認 /api/auth/verify-email*、招待コード・チケット /api/me/*（どれも BILLING_ENABLED の時だけ）
app.include_router(account.router, prefix="/api", tags=["account"])
app.include_router(passkeys.router, prefix="/api/auth", tags=["passkeys"])
app.include_router(oauth.router, prefix="/api/auth", tags=["oauth"])
app.include_router(billing.router, prefix="/api", tags=["billing"])
app.include_router(metrics.router, prefix="/api", tags=["metrics"])
app.include_router(design.router, prefix="/api", tags=["design"])
app.include_router(cards.router, prefix="/api", tags=["cards"])
app.include_router(schedule.router, prefix="/api", tags=["schedule"])
app.include_router(cards.page_router, tags=["cards"])  # /c/{id} 共有ページ（nginx・vite で backend へ回す）
app.add_api_route(
    "/api/my-links/{distribution_id}",
    my_links.delete_my_link_route,
    methods=["DELETE"],
    status_code=status.HTTP_204_NO_CONTENT,
)
# サイトユーザー管理: cookie認証（super_admin 必須）
app.include_router(
    admin.router,
    prefix="/api/auth/admin",
    tags=["site-admin"],
    dependencies=[Depends(get_current_super_admin)],
)
app.include_router(
    admin.guest_router,
    prefix="/api/auth/admin",
    tags=["site-admin"],
    dependencies=[Depends(get_super_admin_or_404)],
)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
    )
