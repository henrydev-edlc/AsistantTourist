"""Health y /locations contra Postgres real (TEST_DATABASE_URL)."""

from src.models.location import Location


async def test_health_ready_with_db_returns_ok(db_client):
    response = await db_client.get("/health/ready")
    assert response.status_code == 200


async def test_locations_filters_by_state_case_insensitive(db_client, db_session):
    db_session.add_all(
        [
            Location(name="Agua Azul", state="Chiapas", category="natural", description="Cascadas"),
            Location(
                name="Monte Albán", state="Oaxaca", category="arqueológico", description="Zona"
            ),
        ]
    )
    await db_session.commit()
    response = await db_client.get("/locations", params={"state": "chiapas"})
    body = response.json()
    assert (body["total"], [item["name"] for item in body["items"]]) == (1, ["Agua Azul"])
