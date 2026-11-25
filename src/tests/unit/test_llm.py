from unittest.mock import AsyncMock

import anthropic
import httpx
import pytest

from src.core import llm
from src.core.exceptions import AgentResponseError, ExternalServiceError
from src.tests.fakes import claude_response


@pytest.fixture
def create_mock(monkeypatch) -> AsyncMock:
    create = AsyncMock(return_value=claude_response('{"ok": true}'))
    fake_client = type("FakeClient", (), {})()
    fake_client.messages = type("FakeMessages", (), {"create": create})()
    monkeypatch.setattr(llm, "get_client", lambda: fake_client)
    return create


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


async def test_llm_call_agent_returns_dict(create_mock):
    result = await llm.call_agent("intent-parser", "hola", model="claude-haiku-5-5")
    assert result == {"ok": True}


async def test_llm_call_agent_haiku_has_no_fallback(create_mock):
    await llm.call_agent("intent-parser", "hola", model="claude-haiku-5-5", effort="low")
    request = create_mock.call_args.kwargs
    assert "extra_body" not in request and request["output_config"] == {"effort": "low"}


async def test_llm_call_agent_sonnet_sends_fallback(create_mock):
    await llm.call_agent("script-writer", "{}", model="claude-sonnet-5-5", effort="medium")
    request = create_mock.call_args.kwargs
    assert request["extra_body"] == {"fallbacks": "default"}
    assert request["extra_headers"] == {"anthropic-beta": llm.FALLBACK_BETA}


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
async def test_llm_call_agent_bad_stop_reason_raises(create_mock, stop_reason):
    create_mock.return_value = claude_response("{}", stop_reason=stop_reason)
    with pytest.raises(AgentResponseError):
        await llm.call_agent("intent-parser", "hola", model="claude-haiku-5-5")


async def test_llm_call_agent_connection_error_raises_external(create_mock):
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    create_mock.side_effect = anthropic.APIConnectionError(request=request)
    with pytest.raises(ExternalServiceError):
        await llm.call_agent("intent-parser", "hola", model="claude-haiku-5-5")


@pytest.mark.parametrize("status_code", [429, 500])
async def test_llm_call_agent_status_error_raises_external(create_mock, status_code):
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    response = httpx.Response(status_code, request=request, json={"error": {}})
    error_class = anthropic.RateLimitError if status_code == 429 else anthropic.InternalServerError
    create_mock.side_effect = error_class("falló", response=response, body=None)
    with pytest.raises(ExternalServiceError):
        await llm.call_agent("intent-parser", "hola", model="claude-haiku-5-5")
