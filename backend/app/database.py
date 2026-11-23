"""
Database connection and session management.
"""
import os
import time

from sqlalchemy import event, exc
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from app.config import settings


# Create async engine
# The production database (Neon) is ~80 ms away, so every round trip counts.
# Instead of pinging on every checkout (pool_pre_ping), only ping connections
# that sat idle long enough to have been dropped by the server/pooler.
def engine_kwargs(url: str) -> dict:
    """接続の枠は設定（環境変数）から。SQLite（試験）は枠の考えが無いので付けない。"""
    kw = {"echo": settings.DEBUG, "future": True, "pool_recycle": 1800}
    if not url.startswith("sqlite"):
        kw.update(pool_size=settings.DB_POOL_SIZE, max_overflow=settings.DB_MAX_OVERFLOW, pool_timeout=settings.DB_POOL_TIMEOUT)
    return kw


def pool_budget_warning(workers: int | None = None) -> str | None:
    """worker 数 × 枠が postgres の max_connections から 10 本を引いた数を超えるなら警告の文を返す。"""
    if workers is None:
        try:
            workers = max(1, int(os.environ.get("WEB_CONCURRENCY", "1")))
        except ValueError:
            workers = 1
    per = settings.DB_POOL_SIZE + settings.DB_MAX_OVERFLOW
    limit = settings.POSTGRES_MAX_CONNECTIONS - 10
    if workers * per > limit:
        return f"DB pool budget: {workers} workers x {per} connections = {workers * per} exceeds {limit} (POSTGRES_MAX_CONNECTIONS - 10); lower DB_POOL_SIZE/DB_MAX_OVERFLOW or WEB_CONCURRENCY"
    return None


engine = create_async_engine(settings.DATABASE_URL, **engine_kwargs(settings.DATABASE_URL))

_IDLE_PING_SECONDS = 60


@event.listens_for(engine.sync_engine, "checkin")
def _remember_checkin(dbapi_connection, connection_record):
    connection_record.info["last_checkin"] = time.monotonic()


@event.listens_for(engine.sync_engine, "checkout")
def _ping_if_idle(dbapi_connection, connection_record, connection_proxy):
    last = connection_record.info.get("last_checkin")
    if last is None or time.monotonic() - last < _IDLE_PING_SECONDS:
        return
    try:
        dbapi_connection.ping()
    except Exception as e:
        # The pool discards this connection and retries with a fresh one.
        raise exc.DisconnectionError() from e

# Create async session factory
async_session_maker = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """Base class for all database models."""
    pass


async def get_db() -> AsyncSession:
    """
    Dependency that provides a database session.
    Ensures the session is closed after use.
    """
    async with async_session_maker() as session:
        try:
            yield session
        finally:
            await session.close()


async def init_db():
    """Initialize database tables."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
