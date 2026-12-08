from types import SimpleNamespace
from unittest.mock import AsyncMock

import aiohttp
import httpx
import pytest
from google.genai import errors

from src.core import llm
from src.core.exceptions import AgentResponseError, ExternalServiceError
from src.tests.fakes import gemini_response

MODEL = "gemini-3.5-flash-lite"


@pytest.fixture
def generate_mock(monkeypatch) -> AsyncMock:
    generate = AsyncMock(return_value=gemini_response('{"ok": true}'))
    fake_client = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate))
    )
    monkeypatch.setattr(llm, "get_client", lambda: fake_client)
    return generate


def test_llm_get_client_sets_timeout_and_retries():
    llm.get_client.cache_clear()
    http_options = llm.get_client()._api_client._http_options
    llm.get_client.cache_clear()
    assert (http_options.timeout, http_options.retry_options.attempts) == (
        llm.REQUEST_TIMEOUT_MS,
        llm.RETRY_ATTEMPTS,
    )


def test_llm_load_prompt_strips_frontmatter():
    prompt = llm.load_prompt("intent-parser")
    assert prompt and not prompt.startswith("---")


def test_llm_load_prompt_missing_agent_raises():
    with pytest.raises(AgentResponseError):
        llm.load_prompt("agente-que-no-existe")


@pytest.mark.parametrize(
    "text",
    ['{"a": 1}', '```json\n{"a": 1}\n```', 'Aquí está:\n{"a": 1}\nListo.'],
    ids=["limpio", "bloque_markdown", "texto_extra"],
)
def test_llm_parse_json_object_extracts_object(text):
    assert llm.parse_json_object(text, "agente") == {"a": 1}


@pytest.mark.parametrize(
    "text",
    ["sin json", '{"a": 1,}', "[1, 2]"],
    ids=["sin_json", "json_invalido", "lista"],
)
def test_llm_parse_json_object_invalid_raises(text):
    with pytest.raises(AgentResponseError):
        llm.parse_json_object(text, "agente")


async def test_llm_call_agent_returns_dict(generate_mock):
    result = await llm.call_agent("intent-parser", "hola", model=MODEL)
    assert result == {"ok": True}


async def test_llm_call_agent_sends_system_prompt_and_json_mode(generate_mock):
    await llm.call_agent("intent-parser", "hola", model=MODEL, max_tokens=1000)
    kwargs = generate_mock.call_args.kwargs
    config = kwargs["config"]
    assert (kwargs["model"], kwargs["contents"]) == (MODEL, "hola")
    assert config.system_instruction == llm.load_prompt("intent-parser")
    assert (config.response_mime_type, config.max_output_tokens) == ("application/json", 1000)


@pytest.mark.parametrize(
    ("effort", "level"), [("low", "MINIMAL"), ("medium", "LOW"), ("high", "MEDIUM")]
)
async def test_llm_call_agent_effort_maps_to_thinking_level(generate_mock, effort, level):
    await llm.call_agent("script-writer", "{}", model=MODEL, effort=effort)
    config = generate_mock.call_args.kwargs["config"]
    assert config.thinking_config.thinking_level == level


@pytest.mark.parametrize("finish_reason", ["SAFETY", "PROHIBITED_CONTENT", "MAX_TOKENS"])
async def test_llm_call_agent_bad_finish_reason_raises(generate_mock, finish_reason):
    generate_mock.return_value = gemini_response("{}", finish_reason=finish_reason)
    with pytest.raises(AgentResponseError):
        await llm.call_agent("intent-parser", "hola", model=MODEL)


async def test_llm_call_agent_blocked_prompt_raises(generate_mock):
    generate_mock.return_value = gemini_response("", block_reason="SAFETY")
    with pytest.raises(AgentResponseError):
        await llm.call_agent("intent-parser", "hola", model=MODEL)


@pytest.mark.parametrize(
    "error",
    [httpx.ConnectError("sin red"), aiohttp.ClientConnectionError("sin red"), TimeoutError()],
    ids=["httpx", "aiohttp", "timeout"],
)
async def test_llm_call_agent_connection_error_raises_external(generate_mock, error):
    generate_mock.side_effect = error
    with pytest.raises(ExternalServiceError):
        await llm.call_agent("intent-parser", "hola", model=MODEL)


@pytest.mark.parametrize("status_code", [429, 500])
async def test_llm_call_agent_status_error_raises_external(generate_mock, status_code):
    error_class = errors.ClientError if status_code == 429 else errors.ServerError
    body = {"error": {"code": status_code, "message": "falló", "status": "ERROR"}}
    generate_mock.side_effect = error_class(status_code, body)
    with pytest.raises(ExternalServiceError):
        await llm.call_agent("intent-parser", "hola", model=MODEL)
