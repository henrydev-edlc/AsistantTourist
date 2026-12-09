import json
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
    agent.return_value = {"narration": "uno dos tres cuatro cinco", "word_count": 99}
    script = await script_service.write_script("Chiapas", PLACES, 35)
    assert (script.word_count, script.estimated_duration) == (5, 2.0)  # 5 / 2.55


async def test_script_writer_english_uses_english_rate(agent):
    agent.return_value = {"narration": "one two three four five six"}
    script = await script_service.write_script("Chiapas", PLACES, 35, "en")
    assert script.estimated_duration == 2.6  # 6 / 2.3


@pytest.mark.parametrize(
    ("duration", "language", "expected"),
    [(35, "es", (89, 112)), (45, "es", (112, 112)), (35, "en", (80, 101)), (45, "en", (101, 101))],
)
def test_script_word_limits_fit_in_45_seconds(duration, language, expected):
    assert script_service.get_word_limits(duration, language) == expected


async def test_script_writer_sends_word_limits(agent):
    agent.return_value = {"narration": "Hola Chiapas"}
    await script_service.write_script("Chiapas", PLACES, 35, "en")
    sent = json.loads(agent.call_args.kwargs["user_content"])
    assert (sent["target_words"], sent["max_words"]) == (80, 101)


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


def sentences(count: int) -> str:
    """count oraciones de 10 palabras."""
    return " ".join([" ".join(["palabra"] * 9) + " fin."] * count)


async def test_script_writer_long_narration_asks_for_shorter_one(agent):
    agent.side_effect = [{"narration": sentences(15)}, {"narration": sentences(9)}]
    script = await script_service.write_script("Chiapas", PLACES, 35)
    retry_payload = json.loads(agent.call_args.kwargs["user_content"])
    assert (script.word_count, retry_payload["previous_word_count"]) == (90, 150)


async def test_script_writer_slightly_long_after_retry_is_kept_for_speedup(agent):
    # 120 palabras: más que el máximo (112) pero dentro de +15% (128); se acelera la voz
    agent.side_effect = [{"narration": sentences(15)}, {"narration": sentences(12)}]
    script = await script_service.write_script("Chiapas", PLACES, 35)
    assert script.word_count == 120


async def test_script_writer_still_too_long_after_retry_is_trimmed(agent):
    agent.side_effect = [{"narration": sentences(15)}, {"narration": sentences(14)}]
    script = await script_service.write_script("Chiapas", PLACES, 35)
    assert script.word_count == 120 and script.narration.endswith("fin.")  # límite 128


async def test_script_writer_long_narration_without_period_is_kept(agent):
    agent.return_value = {"narration": " ".join(["palabra"] * 150)}
    script = await script_service.write_script("Chiapas", PLACES, 35)
    assert script.word_count == 150


async def test_script_writer_narration_within_max_is_not_trimmed(agent):
    narration = " ".join(["palabra"] * 111) + " fin."  # 112 palabras: el máximo en español
    agent.return_value = {"narration": narration}
    script = await script_service.write_script("Chiapas", PLACES, 35)
    assert script.narration == narration


@pytest.mark.parametrize("data", [{}, {"narration": ""}], ids=["sin_narration", "vacia"])
async def test_script_writer_invalid_json_raises(agent, data):
    agent.return_value = data
    with pytest.raises(AgentResponseError):
        await script_service.write_script("Chiapas", PLACES, 25)
