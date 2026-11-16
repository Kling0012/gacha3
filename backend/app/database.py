"""
Database connection and session management.
"""
import time

from sqlalchemy import event, exc
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from app.config import settings


# Create async engine
# The production database (Neon) is ~80 ms away, so every round trip counts.
# Instead of pinging on every checkout (pool_pre_ping), only ping connections
# that sat idle long enough to have been dropped by the server/pooler.
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
    future=True,
    pool_recycle=1800,
)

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
