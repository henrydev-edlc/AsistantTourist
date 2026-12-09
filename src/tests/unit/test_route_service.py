import json
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlparse

import pytest

from src.core.exceptions import AgentResponseError
from src.schemas.agents import Route
from src.services import route_service


@pytest.fixture
def agent(monkeypatch) -> AsyncMock:
    mock = AsyncMock()
    monkeypatch.setattr(route_service, "call_agent", mock)
    return mock


def query(url: str) -> dict:
    return {key: values[0] for key, values in parse_qs(urlparse(url).query).items()}


async def test_route_planner_returns_route(agent):
    agent.return_value = {
        "origin": "Tuxtla Gutiérrez, Chiapas, México",
        "destination": "Palenque, Chiapas, México",
        "transport_mode": "transit",
    }
    route = await route_service.plan_route("¿Cómo llego de Tuxtla a Palenque en camión?", "es")
    assert (route.destination, route.transport_mode) == ("Palenque, Chiapas, México", "transit")


async def test_route_planner_sends_text_and_language(agent):
    agent.return_value = {"destination": "Tulum, Quintana Roo, México"}
    await route_service.plan_route("how do I get to Tulum", "en")
    sent = json.loads(agent.call_args.kwargs["user_content"])
    assert sent == {"text": "how do I get to Tulum", "language": "en"}
    assert agent.call_args.args[0] == "route-planner"


@pytest.mark.parametrize("mode", ["flying", "", None, "TRANSIT "])
async def test_route_planner_normalizes_mode(agent, mode):
    agent.return_value = {"destination": "Tulum", "transport_mode": mode}
    route = await route_service.plan_route("Tulum", "es")
    assert route.transport_mode == ("transit" if mode == "TRANSIT " else "driving")


async def test_route_planner_blank_destination_is_none(agent):
    agent.return_value = {"origin": " ", "destination": ""}
    route = await route_service.plan_route("quiero una ruta", "es")
    assert (route.origin, route.destination) == (None, None)


async def test_route_planner_invalid_json_raises(agent):
    agent.return_value = {"destination": ["no", "es", "texto"]}
    with pytest.raises(AgentResponseError):
        await route_service.plan_route("x", "es")


def test_maps_url_encodes_accents_and_spaces():
    route = Route(origin="Cancún, Quintana Roo, México", destination="Tulum, Quintana Roo, México")
    url = route_service.build_maps_url(route)
    assert url.startswith("https://www.google.com/maps/dir/?api=1&")
    assert "Canc%C3%BAn" in url and " " not in url
    assert query(url) == {
        "api": "1",
        "origin": "Cancún, Quintana Roo, México",
        "destination": "Tulum, Quintana Roo, México",
        "travelmode": "driving",
    }


def test_maps_url_without_origin_omits_it():
    url = route_service.build_maps_url(Route(destination="Hierve el Agua, Oaxaca, México"))
    assert "origin" not in query(url)


@pytest.mark.parametrize(
    ("language", "expected"),
    [("es", ["Tu ubicación", "🚶 Caminando"]), ("en", ["Your location", "🚶 On foot"])],
)
def test_route_reply_language(language, expected):
    route = Route(destination="Tulum, Quintana Roo, México", transport_mode="walking")
    reply = route_service.format_route_reply(route, "https://maps/x", language)
    assert all(text in reply for text in expected)
    assert "https://maps/x" in reply and "Tulum, Quintana Roo, México" in reply


def test_route_build_reply_includes_maps_link():
    route = Route(destination="Tulum, Quintana Roo, México", transport_mode="transit")
    reply = route_service.build_reply(route, "es")
    assert "google.com/maps/dir/" in reply and "travelmode=transit" in reply


def test_route_build_reply_without_destination_asks_again():
    assert route_service.build_reply(Route(), "en") == route_service.NO_ROUTE_REPLY["en"]
