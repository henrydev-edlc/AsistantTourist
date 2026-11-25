from unittest.mock import AsyncMock, MagicMock

from sqlalchemy.exc import OperationalError

from src.dependencies import get_db
from src.main import app


async def test_health_returns_ok(client):
    response = await client.get("/health")
    assert (response.status_code, response.json()) == (200, {"status": "ok"})


async def test_health_ready_db_down_returns_503(client):
    broken_session = MagicMock(
        execute=AsyncMock(side_effect=OperationalError("SELECT 1", {}, None))
    )

    async def broken_db():
        yield broken_session

    app.dependency_overrides[get_db] = broken_db
    response = await client.get("/health/ready")
    assert response.status_code == 503


async def test_locations_invalid_limit_returns_422(client):
    response = await client.get("/locations", params={"limit": 0})
    assert response.status_code == 422
