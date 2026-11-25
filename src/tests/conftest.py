"""Fixtures compartidas.

Las variables de entorno se fijan con valores falsos ANTES de importar `src`, así los
tests nunca usan el `.env` real ni mandan nada a servicios reales. Las variables del
entorno tienen prioridad sobre `.env` en pydantic-settings.

Los tests de DB usan `TEST_DATABASE_URL` (un Postgres desechable, nunca Supabase):
    docker run -d --rm --name pg-test -e POSTGRES_PASSWORD=test -p 55432:5432 postgres:16
    TEST_DATABASE_URL=postgresql+asyncpg://postgres:test@localhost:55432/postgres pytest
Sin esa variable se saltan.
"""

import hashlib
import hmac
import os
from collections.abc import AsyncIterator

TEST_ENV = {
    "WHATSAPP_TOKEN": "test-whatsapp-token",
    "WHATSAPP_PHONE_ID": "1234567890",
    "WHATSAPP_APP_SECRET": "test-app-secret",
    "WHATSAPP_VERIFY_TOKEN": "test-verify-token",
    "ANTHROPIC_API_KEY": "test-anthropic-key",
    "PEXELS_API_KEY": "test-pexels-key",
    "R2_BUCKET": "test-bucket",
    "R2_ACCOUNT_ID": "test-account",
    "R2_PUBLIC_BUCKET": "videos.example.com",
    "R2_ACCESS_KEY_ID": "test-access-key",
    "R2_SECRET_ACCESS_KEY": "test-secret-key",
    # Nunca se conecta en los tests unitarios: el engine es perezoso.
    "DATABASE_URL": "postgresql+asyncpg://test:test@localhost:1/test",
    "WORK_DIR": "/tmp/asistente-turistico-tests",
}
os.environ.update(TEST_ENV)

import httpx  # noqa: E402
import pytest  # noqa: E402
from sqlalchemy.ext.asyncio import (  # noqa: E402
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool  # noqa: E402

from src.config import get_settings  # noqa: E402
from src.dependencies import get_db  # noqa: E402
from src.main import app  # noqa: E402
from src.models import Base  # noqa: E402

get_settings.cache_clear()


def sign(body: bytes, secret: str = TEST_ENV["WHATSAPP_APP_SECRET"]) -> str:
    """Firma x-hub-signature-256 como la manda Meta."""
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    """Cliente HTTP contra la app, sin DB (get_db devuelve None salvo que se sobreescriba)."""

    async def no_db() -> AsyncIterator[None]:
        yield None

    app.dependency_overrides.setdefault(get_db, no_db)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client
    app.dependency_overrides.clear()


@pytest.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    """Sesión contra un Postgres desechable con las tablas recién creadas."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL no definida")
    engine = create_async_engine(url, poolclass=NullPool, connect_args={"statement_cache_size": 0})
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    async with session_maker() as session:
        yield session
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.fixture
def db_client(client: httpx.AsyncClient, db_session: AsyncSession) -> httpx.AsyncClient:
    """Cliente HTTP con get_db apuntando al Postgres de prueba."""

    async def test_db() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_db] = test_db
    return client
