"""
Application configuration settings.
"""
from pydantic_settings import BaseSettings
from pydantic import field_validator
from typing import Optional
import os
import warnings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Application
    APP_NAME: str = "ガチャボックス"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    ENVIRONMENT: str = "development"  # development, staging, production

    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/gacha3"
    # 接続の枠（1 プロセスあたり。worker 数は uvicorn の WEB_CONCURRENCY）。
    # 既定は worker 1 本で 50 人同時（1 人 1 本）に足りる 30＋20 = 50 本。worker を増やすなら .env で枠を減らす
    # （worker 数 × 枠が POSTGRES_MAX_CONNECTIONS − 10 を超えると起動時に警告を出す）。
    DB_POOL_SIZE: int = 30
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_TIMEOUT: float = 5.0  # 枠が空くのを待つ秒数。過ぎたら 503＋Retry-After
    POSTGRES_MAX_CONNECTIONS: int = 100  # 警告の計算にだけ使う。postgres の設定値に合わせる

    # JWT
    SECRET_KEY: str = "your-secret-key-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60  # 1 hour (short-lived)
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7  # 7 days for refresh token

    # Security: Login protection
    MAX_LOGIN_ATTEMPTS: int = 5  # Max failed attempts before lockout
    LOCKOUT_DURATION_MINUTES: int = 30  # Lockout duration in minutes
    LOGIN_RATE_LIMIT_PER_MINUTE: int = 10  # Max login attempts per IP per minute
    # /s/{code}: 存在しない code が WINDOW 秒に LIMIT 回続いた IP は、BLOCK 秒のあいだ失敗を 429 にする
    SHORT_LINK_FAIL_LIMIT: int = 10
    SHORT_LINK_FAIL_WINDOW_SECONDS: int = 600
    SHORT_LINK_BLOCK_SECONDS: int = 900
    DOWNLOAD_RATE_LIMIT_PER_MINUTE: int = 20  # Max download attempts per IP per minute
    REGISTER_RATE_LIMIT_PER_MINUTE: int = 5  # Max invitation registrations per IP per minute
    # ログインなしの端末の受け取りリンク（#389）。ゲストの持ち物だけに効く。回数は 1 時間に、端末ごと・IP ごと
    GUEST_LINK_DAYS: int = 30
    GUEST_DEVICE_BYTES: int = 100 * 1024 * 1024
    GUEST_SITE_BYTES: int = 20 * 1024 * 1024 * 1024
    GUEST_CREATE_PER_HOUR: int = 5
    GUEST_APPEND_PER_HOUR: int = 60
    GUEST_CLEANUP_SECONDS: int = 3600
    OPEN_REGISTRATION: bool = False
    IMPORT_MAX_GACHAS: int = 50
    IMPORT_MAX_PRIZES: int = 500
    IMPORT_MAX_LISTENERS: int = 500
    IMPORT_MAX_BODY_BYTES: int = 10 * 1024 * 1024  # 10MB
    IMPORT_MAX_TAGS: int = 500
    IMPORT_MAX_TOTAL_CLONED_TAGS: int = 1000
    IMPORT_MAX_DRAWS: int = 5000
    IMPORT_MAX_ROLLS: int = 50000
    IMPORT_MAX_PITY_GRANTS: int = 5000
    IMPORT_MAX_DEFERRED_PITY_GRANTS: int = 5000
    IMPORT_MAX_BONUS_USES: int = 5000
    IMPORT_MAX_TARGET_TALLIES: int = 5000
    IMPORT_MAX_DISTRIBUTIONS: int = 5000
    IMPORT_RATE_LIMIT_PER_MINUTE: int = 10

    # Redis (for rate limiting)
    REDIS_URL: str = "redis://localhost:6379/0"

    # Trusted proxy IPs or CIDR ranges (comma-separated) - only these can set X-Forwarded-For
    # Set to the IP or range of your reverse proxy (e.g., Caddy, Nginx, 172.16.0.0/12)
    TRUSTED_PROXY_IPS: str = "127.0.0.1,::1"

    # File Upload
    UPLOAD_DIR: str = "uploads"
    MAX_FILE_SIZE: int = 100 * 1024 * 1024  # 100MB
    # Direct upload host base URL (e.g. https://upload.klinglab.site/gatyabox).
    # When set, GET /api/uploads/endpoint issues this URL plus a short-lived
    # token so clients upload there directly, bypassing the CF 100MB proxy
    # limit. Empty = clients upload same-origin as before.
    UPLOAD_BASE_URL: str = ""
    # Chunked upload (server-side reassembly): files are sent in chunks of
    # UPLOAD_CHUNK_BYTES so each request stays under the CF 100MB body limit.
    # Sessions older than UPLOAD_SESSION_TTL_SECONDS are discarded.
    UPLOAD_CHUNK_BYTES: int = 16 * 1024 * 1024
    UPLOAD_SESSION_TTL_SECONDS: int = 24 * 3600
    # 無料プランの合計の容量（2026-11-28 利用者「無料 1GB・300 で 3GB・500 で 5GB」）。新しい登録にもこの値を書く。
    # プランごとの合計は PLAN_QUOTA_BYTES_300・_500。照合は services/entitlements.py の quota_for だけが持つ
    DEFAULT_STORAGE_QUOTA_BYTES: int = 1 * 1024 * 1024 * 1024  # 1GB
    ALLOWED_EXTENSIONS: set = {
        "jpg", "jpeg", "png", "gif", "webp", "bmp", "tiff", "ico",  # Images
        "mp4", "mov", "avi", "mkv", "webm", "flv", "wmv", "m4v",  # Videos
        "mp3", "wav", "flac", "ogg", "aac", "m4a", "wma", "opus",  # Audio
        "pdf", "zip", "rar", "7z",  # Documents/Archives
        "txt", "csv", "json", "xml",  # Text
        "doc", "docx", "xls", "xlsx", "ppt", "pptx",  # Office
        "psd", "ai", "eps", "svg",  # Design
    }

    # Frontend
    FRONTEND_URL: str = "http://localhost:5173"

    # CORS
    CORS_ORIGINS: list = ["http://localhost:5173", "http://localhost:3000"]

    @field_validator("CORS_ORIGINS")
    @classmethod
    def validate_cors_origins(cls, v: list, info) -> list:
        """Strip insecure http:// origins in production."""
        environment = info.data.get("ENVIRONMENT", "development")
        if environment == "production":
            insecure = [o for o in v if o.startswith("http://") and "localhost" not in o]
            if insecure:
                import warnings
                warnings.warn(
                    f"Removing insecure HTTP origins from CORS in production: {insecure}",
                    UserWarning,
                )
                return [o for o in v if o not in insecure]
        return v

    # SMTP / Email
    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""
    SMTP_ENABLED: bool = False
    SMTP_STARTTLS: bool = True  # mailpit など TLS の無い開発用 SMTP は false
    # Discord の Bot（#113）。トークンと client secret は秘密。Developer Portal で作って .env に入れる。3 つそろうと使える
    DISCORD_BOT_TOKEN: str = ""
    DISCORD_CLIENT_ID: str = ""
    DISCORD_CLIENT_SECRET: str = ""
    DISCORD_API_BASE: str = "https://discord.com/api/v10"  # Dev は入れ物の中の偽の API
    DISCORD_AUTHORIZE_URL: str = "https://discord.com/oauth2/authorize"
    SMTP_SKIP_SSL_VERIFY: bool = False  # 開発環境用：SSL証明書検証をスキップ
    # 宛先の許可リスト（2026-11-22）。カンマ区切りでアドレスか @ドメイン。空なら今まで通り全部 SMTP_HOST へ。
    # 設定があれば、合わない宛先は SMTP_FALLBACK_HOST:SMTP_FALLBACK_PORT（TLS なし・認証なし、Dev の mailpit）へ。
    SMTP_ALLOW_TO: str = ""
    SMTP_FALLBACK_HOST: str = ""
    SMTP_FALLBACK_PORT: int = 1025

    # 有料プラン（2026-11-24 設計案 v13）。BILLING_ENABLED が false なら /plan・デザイン・メール確認の促し・
    # Discord の有効の枠・招待コードは全部出ない（今と同じ見た目・動き）。秘密は env/ の 600、木に置かない
    BILLING_ENABLED: bool = False
    STRIPE_SECRET_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""
    STRIPE_PRICE_300: str = ""
    STRIPE_PRICE_500: str = ""
    STRIPE_API_BASE: str = "https://api.stripe.com/v1"
    STRIPE_API_VERSION: str = "2026-11-18.endive"
    STRIPE_CHECKOUT_REUSE_SECONDS: int = 3600
    # プランごとの合計の容量（追加分ではなく合計）。無料は DEFAULT_STORAGE_QUOTA_BYTES
    PLAN_QUOTA_BYTES_300: int = 3 * 1024 * 1024 * 1024  # 3GB
    PLAN_QUOTA_BYTES_500: int = 5 * 1024 * 1024 * 1024  # 5GB
    DISCORD_SLOTS_FREE: int = 2
    DISCORD_SLOTS_300: int = 3
    DISCORD_SLOTS_500: int = 5
    DESIGN_IMAGES_MAX: int = 20
    SHARED_CARD_DAYS: int = 90
    SHARED_CARD_MAX_PER_USER: int = 50  # 期限内の共有カードは 1 人この枚数まで（#540）
    # 招待コード
    INVITE_CODE_MAX_USES: int = 20
    INVITE_TICKET_DAYS: int = 14
    INVITE_CODE_FAIL_LIMIT_PER_HOUR: int = 10
    # メール確認
    EMAIL_VERIFY_EXPIRE_MINUTES: int = 30
    EMAIL_VERIFY_MAX_ATTEMPTS: int = 5
    # パスキー（WebAuthn）。RP_ID が空ならパスキーは出ない
    WEBAUTHN_RP_ID: str = ""
    WEBAUTHN_RP_NAME: str = "ガチャボックス"
    WEBAUTHN_ORIGINS: str = ""  # カンマ区切り
    # 外部ログイン。client id と secret がそろった物だけ出る。Discord は Bot と同じアプリ（DISCORD_CLIENT_ID/SECRET）
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    X_CLIENT_ID: str = ""
    X_CLIENT_SECRET: str = ""
    DISCORD_LOGIN_ENABLED: bool = False  # Bot の鍵とは別に、ログインに使うかを決める
    OAUTH_REDIRECT_BASE: str = ""  # 例 https://pon.klinglab.app。空なら FRONTEND_URL
    X_LOGIN_PAUSED: bool = False  # X API のクレジットが尽きた時に止める
    # 広告（受け取りページ）。配信コードが空の設置では出ない
    ADS_ENABLED: bool = False

    # 特定商取引法に基づく表記（#378）。値は設置の環境変数で渡す（コードに書かない）。
    # BILLING_ENABLED が true でも必須の値が欠けていれば /api/legal/tokushoho は 404（表記もリンクも出ない）
    LEGAL_SELLER_NAME: str = ""
    LEGAL_REPRESENTATIVE: str = ""
    LEGAL_ADDRESS: str = ""
    LEGAL_PHONE: str = ""
    LEGAL_EMAIL: str = ""
    LEGAL_HOURS: str = ""
    # true なら住所・電話は「請求があれば遅滞なく開示する」の一文になり、値は空でよい
    LEGAL_DISCLOSE_ON_REQUEST: bool = False

    @field_validator("SECRET_KEY")
    @classmethod
    def validate_secret_key(cls, v: str, info) -> str:
        """Validate SECRET_KEY is not using default in production."""
        environment = info.data.get("ENVIRONMENT", "development")
        default_key = "your-secret-key-change-in-production"

        if v == default_key and environment == "production":
            raise ValueError(
                "SECRET_KEY must be set in production! "
                "Generate a secure key with: python -c \"import secrets; print(secrets.token_urlsafe(32))\""
            )

        if v == default_key and environment != "development":
            warnings.warn(
                "Using default SECRET_KEY in non-development environment. "
                "Set a secure SECRET_KEY in .env file.",
                UserWarning
            )

        return v

    class Config:
        env_file = ".env"
        case_sensitive = True
        # .env には compose 用の変数等、Settings 未定義のキーも置かれる運用のため、
        # 未知の変数があっても起動不能にしない
        extra = "ignore"


settings = Settings()
