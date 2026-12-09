from unittest.mock import AsyncMock

import pytest

from src.core.exceptions import AgentResponseError
from src.services import intent_service


@pytest.fixture
def agent(monkeypatch) -> AsyncMock:
    mock = AsyncMock()
    monkeypatch.setattr(intent_service, "call_agent", mock)
    return mock


async def test_intent_parser_detects_tourism_query(agent):
    agent.return_value = {
        "is_tourism": True,
        "location": "Chiapas",
        "type": "natural",
        "count": 3,
        "duration": 40,
    }
    intent = await intent_service.parse_intent("3 lugares naturales en Chiapas, 40 segundos")
    assert (intent.is_tourism, intent.location, intent.type, intent.count, intent.duration) == (
        True,
        "Chiapas",
        "natural",
        3,
        40,
    )


async def test_intent_parser_uses_intent_model_with_low_effort(agent):
    agent.return_value = {"is_tourism": False}
    await intent_service.parse_intent("hola")
    assert agent.call_args.kwargs["model"] == "gemini-3.5-flash-lite"
    assert agent.call_args.kwargs["effort"] == "low"


async def test_intent_parser_not_tourism_keeps_reason(agent):
    agent.return_value = {"is_tourism": False, "reason": "saludo"}
    intent = await intent_service.parse_intent("hola")
    assert (intent.is_tourism, intent.reason, intent.count) == (False, "saludo", None)


async def test_intent_parser_missing_fields_use_defaults(agent):
    agent.return_value = {"is_tourism": True, "location": "Oaxaca"}
    intent = await intent_service.parse_intent("Oaxaca")
    assert (intent.type, intent.count, intent.duration) == ("general", 5, 35)


@pytest.mark.parametrize(
    ("count", "duration", "expected"),
    [(10, 60, (5, 45)), (0, 0, (5, 35)), (-2, 15, (1, 35)), (1, 45, (1, 45)), (2, 35, (2, 35))],
    ids=["altos", "cero_usa_default", "negativo_y_corto", "maximo", "minimo"],
)
async def test_intent_parser_out_of_range_values_are_clamped(agent, count, duration, expected):
    agent.return_value = {
        "is_tourism": True,
        "location": "Yucatán",
        "count": count,
        "duration": duration,
    }
    intent = await intent_service.parse_intent("Yucatán")
    assert (intent.count, intent.duration) == expected


@pytest.mark.parametrize(
    ("language", "expected"),
    [(None, "es"), ("en", "en"), (" EN ", "en"), ("es", "es"), ("fr", "es"), ("", "es")],
    ids=["ausente", "en", "en_mayusculas", "es", "otro_idioma", "vacio"],
)
async def test_intent_parser_language_defaults_to_spanish(agent, language, expected):
    agent.return_value = {"is_tourism": True, "location": "Oaxaca"}
    if language is not None:
        agent.return_value["language"] = language
    intent = await intent_service.parse_intent("Oaxaca")
    assert intent.language == expected


async def test_intent_parser_intent_defaults_to_video(agent):
    agent.return_value = {"is_tourism": True, "location": "Palenque", "intent": "otra"}
    intent = await intent_service.parse_intent("Palenque")
    assert intent.intent == "video"


async def test_intent_parser_route_does_not_need_location(agent):
    agent.return_value = {"is_tourism": True, "location": None, "intent": "route"}
    intent = await intent_service.parse_intent("quiero una ruta")
    assert (intent.is_tourism, intent.intent) == (True, "route")


async def test_intent_parser_not_tourism_is_never_route(agent):
    agent.return_value = {"is_tourism": False, "reason": "saludo", "intent": "route"}
    intent = await intent_service.parse_intent("hola")
    assert intent.intent == "video"


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        (None, "other"),
        ("farewell", "farewell"),
        (" GREETING ", "greeting"),
        ("otra", "other"),
        ("", "other"),
    ],
    ids=["ausente", "farewell", "mayusculas", "desconocido", "vacio"],
)
async def test_intent_parser_not_tourism_kind(agent, kind, expected):
    agent.return_value = {"is_tourism": False, "reason": "x"}
    if kind is not None:
        agent.return_value["kind"] = kind
    intent = await intent_service.parse_intent("gracias")
    assert intent.kind == expected


async def test_intent_parser_tourism_has_no_kind(agent):
    agent.return_value = {"is_tourism": True, "location": "Oaxaca", "kind": "farewell"}
    intent = await intent_service.parse_intent("gracias, quiero ir a Oaxaca")
    assert intent.kind is None


async def test_intent_parser_tourism_without_location_kind_is_other(agent):
    agent.return_value = {"is_tourism": True, "location": None}
    intent = await intent_service.parse_intent("quiero viajar")
    assert (intent.is_tourism, intent.kind) == (False, "other")


async def test_intent_parser_route_has_no_kind(agent):
    agent.return_value = {"is_tourism": True, "location": None, "intent": "route"}
    intent = await intent_service.parse_intent("quiero una ruta")
    assert intent.kind is None


async def test_intent_parser_not_tourism_keeps_language(agent):
    agent.return_value = {"is_tourism": False, "reason": "saludo", "language": "en"}
    intent = await intent_service.parse_intent("hello")
    assert intent.language == "en"


async def test_intent_parser_tourism_without_location_is_not_tourism(agent):
    agent.return_value = {"is_tourism": True, "location": None}
    intent = await intent_service.parse_intent("quiero ir a la playa")
    assert (intent.is_tourism, intent.reason) == (False, "sin ubicación")


@pytest.mark.parametrize(
    "data",
    [
        {"location": "Chiapas"},
        {"is_tourism": True, "location": "Chiapas", "type": "nocturno"},
        {"is_tourism": True, "location": "Chiapas", "count": "muchos"},
    ],
    ids=["falta_is_tourism", "type_invalido", "count_no_numerico"],
)
async def test_intent_parser_invalid_json_raises(agent, data):
    agent.return_value = data
    with pytest.raises(AgentResponseError):
        await intent_service.parse_intent("Chiapas")


async def test_intent_parser_agent_error_propagates(agent):
    agent.side_effect = AgentResponseError("intent-parser no devolvió JSON")
    with pytest.raises(AgentResponseError):
        await intent_service.parse_intent("Chiapas")
