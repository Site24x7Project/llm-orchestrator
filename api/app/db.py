# api/app/db.py
import asyncio
import logging
from sqlalchemy.ext.asyncio import create_async_engine, AsyncEngine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import declarative_base
from sqlalchemy import text
from .config import settings

logger = logging.getLogger(__name__)

Base = declarative_base()
_engine: AsyncEngine | None = None
AsyncSessionLocal: async_sessionmaker[AsyncSession] | None = None

def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        _engine = create_async_engine(settings.DATABASE_URL, echo=False, future=True, pool_pre_ping=True)
    return _engine

def get_session_maker() -> async_sessionmaker[AsyncSession]:
    global AsyncSessionLocal
    if AsyncSessionLocal is None:
        AsyncSessionLocal = async_sessionmaker(bind=get_engine(), expire_on_commit=False, class_=AsyncSession)
    return AsyncSessionLocal

async def init_db():
    """
    Initialize the database (create tables). For local dev we create all tables
    from SQLAlchemy models (import side-effect). In production use migrations.
    """
    engine = get_engine()
    # Import models so Base.metadata has tables
    try:
        # Lazy import to avoid circular imports
        from . import models  # noqa: F401
    except Exception as exc:
        logger.exception("Error importing models for DB initialization: %s", exc)
        raise

    # Create tables if they do not exist (SQLite local dev). Use migrations in prod.
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables ensured/created.")

# Dependency for FastAPI endpoints
async def get_db_session() -> AsyncSession:
    Session = get_session_maker()
    async with Session() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
