"""Cliente de Claude para los agentes LLM.

Lee el prompt de `.claude/agents/<nombre>.md`, le quita el frontmatter y lo usa como
system prompt. Devuelve el JSON de la respuesta como dict; la validación contra el
schema la hace cada wrapper en `services/`.
"""

import json
import logging
import re
from functools import lru_cache

import anthropic

from src.config import get_settings
from src.core.exceptions import AgentResponseError, ExternalServiceError

logger = logging.getLogger(__name__)

FRONTMATTER_PATTERN = re.compile(r"\A---\n.*?\n---\n", re.DOTALL)
JSON_OBJECT_PATTERN = re.compile(r"\{.*\}", re.DOTALL)
FALLBACK_BETA = "server-side-fallback-2026-07-01"


@lru_cache
def load_prompt(agent_name: str) -> str:
    path = get_settings().AGENTS_DIR / f"{agent_name}.md"
    if not path.is_file():
        raise AgentResponseError(f"No existe el prompt del agente {agent_name}: {path}")
    return FRONTMATTER_PATTERN.sub("", path.read_text(encoding="utf-8"), count=1).strip()


@lru_cache
def get_client() -> anthropic.AsyncAnthropic:
    return anthropic.AsyncAnthropic(api_key=get_settings().ANTHROPIC_API_KEY)


def parse_json_object(text: str, agent_name: str) -> dict:
    """Extrae el primer objeto JSON del texto (tolera ```json ... ``` o texto extra)."""
    match = JSON_OBJECT_PATTERN.search(text)
    if match is None:
        raise AgentResponseError(f"{agent_name} no devolvió JSON: {text[:200]!r}")
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError as error:
        raise AgentResponseError(f"{agent_name} devolvió JSON inválido: {error}") from error
    if not isinstance(data, dict):
        raise AgentResponseError(f"{agent_name} no devolvió un objeto JSON")
    return data


async def call_agent(
    agent_name: str,
    user_content: str,
    model: str,
    effort: str = "low",
    max_tokens: int = 4000,
) -> dict:
    """Llama al agente y devuelve su respuesta JSON como dict."""
    request: dict = {
        "model": model,
        "max_tokens": max_tokens,
        "system": load_prompt(agent_name),
        "messages": [{"role": "user", "content": user_content}],
        "output_config": {"effort": effort},
    }
    if model.startswith("claude-sonnet-5-5"):
        # Si el clasificador de seguridad rechaza, la API reintenta con otro modelo.
        request["extra_headers"] = {"anthropic-beta": FALLBACK_BETA}
        request["extra_body"] = {"fallbacks": "default"}

    try:
        response = await get_client().messages.create(**request)
    except anthropic.RateLimitError as error:
        raise ExternalServiceError(f"Claude rate limit en {agent_name}: {error}") from error
    except anthropic.APIStatusError as error:
        raise ExternalServiceError(
            f"Claude respondió {error.status_code} en {agent_name}: {error.message}"
        ) from error
    except anthropic.APIConnectionError as error:
        raise ExternalServiceError(f"Sin conexión con Claude en {agent_name}: {error}") from error

    if response.stop_reason == "refusal":
        raise AgentResponseError(f"{agent_name} rechazó la petición (refusal)")
    if response.stop_reason == "max_tokens":
        raise AgentResponseError(f"{agent_name} se quedó sin tokens (max_tokens={max_tokens})")

    text = "".join(block.text for block in response.content if block.type == "text")
    logger.info(f"Agente {agent_name} respondió (request_id={response._request_id})")
    return parse_json_object(text, agent_name)
