from unittest.mock import AsyncMock

import pytest

from src.core.exceptions import AgentResponseError
from src.schemas.agents import Place
from src.services import script_service

PLACES = [
    Place(
        name="Cañón del Sumidero",
        description="Cañón con paredes de 1000 m",
        short_description="Cañón del río Grijalva cerca de Tuxtla Gutiérrez",
        category="natural",
        keywords_pexels=["canyon river"],
    )
]


@pytest.fixture
def agent(monkeypatch) -> AsyncMock:
    mock = AsyncMock()
    monkeypatch.setattr(script_service, "call_agent", mock)
    return mock


async def test_script_writer_recalculates_word_count(agent):
    agent.return_value = {"narration": "uno dos tres cuatro", "word_count": 99}
    script = await script_service.write_script("Chiapas", PLACES, 25)
    assert (script.word_count, script.estimated_duration) == (4, 1.5)


async def test_script_writer_sends_places_and_duration(agent):
    agent.return_value = {"narration": "Hola Chiapas"}
    await script_service.write_script("Chiapas", PLACES, 25)
    content = agent.call_args.kwargs["user_content"]
    assert "Cañón del Sumidero" in content and '"duration": 25' in content
    assert "río Grijalva" in content and '"language": "es"' in content


async def test_script_writer_sends_english_language(agent):
    agent.return_value = {"narration": "Welcome to Chiapas"}
    await script_service.write_script("Chiapas", PLACES, 35, "en")
    assert '"language": "en"' in agent.call_args.kwargs["user_content"]


async def test_script_writer_long_narration_does_not_raise(agent):
    agent.return_value = {"narration": " ".join(["palabra"] * 200)}
    script = await script_service.write_script("Chiapas", PLACES, 25)
    assert script.estimated_duration > 25


@pytest.mark.parametrize("data", [{}, {"narration": ""}], ids=["sin_narration", "vacia"])
async def test_script_writer_invalid_json_raises(agent, data):
    agent.return_value = data
    with pytest.raises(AgentResponseError):
        await script_service.write_script("Chiapas", PLACES, 25)
