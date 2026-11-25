"""Engine y sesiones async de SQLAlchemy contra Supabase Postgres (asyncpg)."""

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.config import get_settings

# statement_cache_size=0: compatible con el pooler de Supabase (pgbouncer).
engine = create_async_engine(
    get_settings().DATABASE_URL,
    pool_pre_ping=True,
    connect_args={"statement_cache_size": 0},
)

async_session_maker = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    """Una sesión por uso. La cierra al terminar."""
    async with async_session_maker() as session:
        yield session
