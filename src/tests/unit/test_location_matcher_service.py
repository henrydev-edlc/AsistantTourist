import logging
from unittest.mock import AsyncMock

import pytest

from src.core.exceptions import AgentResponseError
from src.schemas.agents import Intent
from src.services import location_matcher_service


def make_place(name: str) -> dict:
    return {
        "name": name,
        "description": f"Descripción de {name}",
        "category": "natural",
        "keywords_pexels": ["waterfall jungle", " "],
    }


@pytest.fixture
def agent(monkeypatch) -> AsyncMock:
    mock = AsyncMock()
    monkeypatch.setattr(location_matcher_service, "call_agent", mock)
    return mock


@pytest.fixture
def intent() -> Intent:
    return Intent(is_tourism=True, location="Chiapas", type="natural", count=2, duration=25)


async def test_location_matcher_returns_places(agent, intent):
    agent.return_value = {"location": "Chiapas", "places": [make_place("Agua Azul")]}
    result = await location_matcher_service.match_places(intent)
    assert [place.name for place in result.places] == ["Agua Azul"]


async def test_location_matcher_cleans_empty_keywords(agent, intent):
    agent.return_value = {"location": "Chiapas", "places": [make_place("Agua Azul")]}
    result = await location_matcher_service.match_places(intent)
    assert result.places[0].keywords_pexels == ["waterfall jungle"]


async def test_location_matcher_more_places_than_count_are_trimmed(agent, intent):
    agent.return_value = {
        "location": "Chiapas",
        "places": [make_place(name) for name in ["A", "B", "C"]],
    }
    result = await location_matcher_service.match_places(intent)
    assert [place.name for place in result.places] == ["A", "B"]


async def test_location_matcher_sends_intent_as_json(agent, intent):
    agent.return_value = {"location": "Chiapas", "places": [make_place("A")]}
    await location_matcher_service.match_places(intent)
    assert '"location":"Chiapas"' in agent.call_args.kwargs["user_content"]


async def test_location_matcher_warning_is_logged(agent, intent, caplog):
    agent.return_value = {
        "location": "Chiapas",
        "places": [make_place("A")],
        "warning": "pocos lugares naturales",
    }
    with caplog.at_level(logging.WARNING):
        await location_matcher_service.match_places(intent)
    assert "pocos lugares naturales" in caplog.text


async def test_location_matcher_no_places_returns_empty(agent, intent):
    agent.return_value = {"location": "Chiapas", "places": [], "warning": "sin lugares"}
    result = await location_matcher_service.match_places(intent)
    assert result.places == []


async def test_location_matcher_keeps_short_description(agent, intent):
    place = make_place("Agua Azul") | {"short_description": "Cascadas sobre el río Tulijá"}
    agent.return_value = {"location": "Chiapas", "places": [place]}
    result = await location_matcher_service.match_places(intent)
    assert result.places[0].short_description == "Cascadas sobre el río Tulijá"


@pytest.mark.parametrize(
    "place_override",
    [{"keywords_pexels": []}, {"keywords_pexels": ["a", "b", "c", "d"]}],
    ids=["sin_keywords", "demasiadas_keywords"],
)
async def test_location_matcher_invalid_place_raises(agent, intent, place_override):
    agent.return_value = {"location": "Chiapas", "places": [make_place("A") | place_override]}
    with pytest.raises(AgentResponseError):
        await location_matcher_service.match_places(intent)


@pytest.mark.parametrize(
    ("category", "expected"),
    [
        ("cultural", "histórico"),
        ("Natural ", "natural"),
        ("historico", "histórico"),
        ("otra", "urbano"),
    ],
    ids=["cultural", "mayusculas", "sin_acento", "desconocida"],
)
async def test_location_matcher_unknown_category_is_mapped(agent, intent, category, expected):
    agent.return_value = {
        "location": "Chiapas",
        "places": [make_place("A") | {"category": category}],
    }
    result = await location_matcher_service.match_places(intent)
    assert result.places[0].category == expected
