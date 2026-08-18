"""
管理者専用API - 独立したアプリケーション
外部アクセスを遮断し、内部ネットワークのみからアクセス可能
"""
import os
from typing import Annotated
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncSession
import secrets

from app.config import Settings
from app.database import get_db
from app.routers import admin
from app.services.auth import get_user_by_id
from app.models.user import User

settings = Settings()

# 管理者専用FastAPIアプリケーション
app = FastAPI(
    title="ガチャボックス - 管理者API",
    description="サイト管理者専用の内部API（外部アクセス禁止）",
    version="3.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# CORS設定 - フロントエンドからのアクセスのみ許可
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://frontend:5173"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Basic認証設定
security = HTTPBasic()

# 管理者認証情報（環境変数から取得・フォールバックなし）
def _require_admin_credential(name: str) -> str:
    value = os.getenv(name, "")
    if not value:
        raise RuntimeError(
            f"{name} is not set. Configure it in the environment file; "
            "the admin API refuses to start with default credentials."
        )
    return value


ADMIN_USERNAME = _require_admin_credential("ADMIN_USERNAME")
ADMIN_PASSWORD = _require_admin_credential("ADMIN_PASSWORD")


def verify_admin_credentials(
    credentials: Annotated[HTTPBasicCredentials, Depends(security)]
):
    """
    Basic認証で管理者を検証（レート制限付き）
    """
    import time as _time
    _admin_auth_attempts: dict = verify_admin_credentials._attempts
    now = _time.time()
    ip = "admin_api"  # Admin API is internal-only, single key is sufficient
    attempts = _admin_auth_attempts.get(ip, [])
    # Remove attempts older than 60 seconds
    attempts = [t for t in attempts if now - t < 60]
    if len(attempts) >= 10:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="認証試行回数が多すぎます。しばらく待ってから再度お試しください。",
        )

    correct_username = secrets.compare_digest(credentials.username, ADMIN_USERNAME)
    correct_password = secrets.compare_digest(credentials.password, ADMIN_PASSWORD)

    if not (correct_username and correct_password):
        attempts.append(now)
        _admin_auth_attempts[ip] = attempts
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="認証に失敗しました",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials.username

verify_admin_credentials._attempts = {}


@app.get("/")
async def root():
    """管理者APIルート"""
    return {
        "service": "ガチャボックス - 管理者API",
        "version": "3.0.0",
        "status": "running",
        "warning": "このAPIは内部管理専用です"
    }


@app.get("/health")
async def health_check():
    """ヘルスチェック"""
    return {"status": "healthy"}


@app.post("/reset-all-data")
async def reset_all_data(
    credentials: Annotated[HTTPBasicCredentials, Depends(security)],
    db: AsyncSession = Depends(get_db)
):
    """開発用：全データ削除"""
    verify_admin_credentials(credentials)
    if settings.ENVIRONMENT != "development":
        raise HTTPException(status_code=403, detail="開発環境でのみ使用可能です")
    from sqlalchemy import text
    # Whitelist of allowed tables to prevent SQL injection
    _ALLOWED_TABLES = frozenset({
        'gacha_rolls', 'gacha_prizes', 'gacha_sets',
        'distributions', 'files', 'targets',
        'prize_tags', 'projects', 'invitation_tokens', 'users',
    })
    tables = list(_ALLOWED_TABLES)
    deleted = {}
    for t in tables:
        r = await db.execute(text(f'DELETE FROM {t}'))
        deleted[t] = r.rowcount
    await db.commit()
    return {"message": "全データを削除しました", "deleted": deleted}


# 管理者ルーターを追加（Basic認証必須）
app.include_router(
    admin.router,
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(verify_admin_credentials)]
)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.admin_main:app",
        host="0.0.0.0",
        port=8001,
        reload=True
    )
