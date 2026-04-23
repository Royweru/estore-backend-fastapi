import os
import ssl
from collections.abc import AsyncGenerator
from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from urllib.parse import urlparse, urlunparse

from app.core.config import get_settings

load_dotenv()

settings = get_settings()

def _build_async_url() -> str:
    """Convert a standard DATABASE_URL into asyncpg format."""
    raw = os.getenv("DATABASE_URL", "is_empty")
    if not raw:
        raise ValueError("DATABASE_URL environment variable is not set")
    
    # Parse the URL and remove the query string completely (where ?sslmode=require lives)
    # because asyncpg expects ssl to be passed via connect_args, not the URL string.
    parsed = urlparse(raw)
    clean_url = urlunparse((parsed.scheme, parsed.netloc, parsed.path, parsed.params, "", parsed.fragment))

    if clean_url.startswith("postgresql://"):
        return clean_url.replace("postgresql://", "postgresql+asyncpg://", 1)
    if clean_url.startswith("postgres://"):
        return clean_url.replace("postgres://", "postgresql+asyncpg://", 1)
    return clean_url



def _get_ssl_context():
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx

engine = create_async_engine(
    _build_async_url(),
    echo=False,
    pool_pre_ping=True,
    pool_recycle=180,  # Lower - Neon terminates idle connections faster
    pool_size=5,       # Smaller pool for Neon free tier
    max_overflow=2,
    pool_timeout=10,
    # connect_args={
    #     "ssl": _get_ssl_context(),
    #     "timeout": 60,
    #     "command_timeout": 60,
    #     "server_settings": {
    #         "application_name": "estore-api",
    #         "jit": "off",
    #         "statement_cache": "off",  # Neon recommends disabling this
    #     },
    #     "statement_cache_size": 0,  # Disable prepared statements
    # },
)

AsyncSessionFactory = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionFactory() as session:
        yield session


async def ping_database() -> bool:
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


async def close_db() -> None:
    await engine.dispose()
