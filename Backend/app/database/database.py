"""Async SQLAlchemy database engine and session management for Neon PostgreSQL."""

from typing import AsyncGenerator, Dict, Tuple
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings
from app.utils.logger import get_logger

logger = get_logger(__name__)


class Base(DeclarativeBase):
    """Base declarative class for all SQLAlchemy ORM models."""


def _prepare_neon_async_url(raw_url: str) -> Tuple[str, Dict[str, object]]:
    """Convert a standard Neon postgresql:// URL into an asyncpg-compatible URL.

    asyncpg rejects libpq query parameters like `sslmode` and `channel_binding`,
    so we strip those from the URL and pass `ssl="require"` via connect_args.
    """
    if not raw_url:
        raise RuntimeError(
            "DATABASE_URL is not configured. Set your Neon PostgreSQL URL in Backend/.env."
        )

    normalized = raw_url.strip()
    if normalized.startswith("postgres://"):
        normalized = normalized.replace("postgres://", "postgresql+asyncpg://", 1)
    elif normalized.startswith("postgresql://"):
        normalized = normalized.replace("postgresql://", "postgresql+asyncpg://", 1)

    parsed = urlparse(normalized)
    query_params = parse_qs(parsed.query)
    connect_args: Dict[str, object] = {}

    ssl_modes = query_params.pop("sslmode", [])
    query_params.pop("channel_binding", None)

    if ssl_modes and ssl_modes[0] in {"require", "verify-ca", "verify-full"}:
        connect_args["ssl"] = "require"
    elif "neon.tech" in (parsed.hostname or ""):
        # Neon always requires TLS
        connect_args["ssl"] = "require"

    clean_query = urlencode(query_params, doseq=True)
    clean_url = urlunparse(parsed._replace(query=clean_query))
    return clean_url, connect_args


_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    """Lazily create and cache the async SQLAlchemy engine."""
    global _engine, _session_factory
    if _engine is None:
        settings = get_settings()
        db_url, connect_args = _prepare_neon_async_url(settings.DATABASE_URL)
        _engine = create_async_engine(
            db_url,
            echo=False,
            pool_pre_ping=True,
            pool_recycle=300,
            connect_args=connect_args,
        )
        _session_factory = async_sessionmaker(
            bind=_engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return the async session factory, initializing the engine if needed."""
    if _session_factory is None:
        get_engine()
    assert _session_factory is not None
    return _session_factory


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding an async database session."""
    session_factory = get_session_factory()
    async with session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def init_db() -> None:
    """Create database tables on startup if they do not exist yet."""
    # Import models so SQLAlchemy registers their metadata before create_all
    from app.models import task_model, user_model  # noqa: F401

    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Ensure new columns exist on already-created Neon tables
        await conn.execute(
            text("ALTER TABLE tasks ADD COLUMN IF NOT EXISTS generated_file JSON")
        )
    logger.info("Database schema verified successfully.")
