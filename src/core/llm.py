"""Cliente de Gemini para los agentes LLM.

Lee el prompt de `.claude/agents/<nombre>.md`, le quita el frontmatter y lo usa como
system instruction. Devuelve el JSON de la respuesta como dict; la validación contra el
schema la hace cada wrapper en `services/`.
"""

import json
import logging
import re
from functools import lru_cache

import aiohttp
import httpx
from google import genai
from google.genai import errors, types

from src.config import get_settings
from src.core.exceptions import AgentResponseError, ExternalServiceError

logger = logging.getLogger(__name__)

FRONTMATTER_PATTERN = re.compile(r"\A---\n.*?\n---\n", re.DOTALL)
JSON_OBJECT_PATTERN = re.compile(r"\{.*\}", re.DOTALL)
# "effort" se traduce al nivel de razonamiento de Gemini 3.x
# (thinking_budget da 400 en gemini-3.5-flash-lite).
THINKING_LEVELS = {"low": "MINIMAL", "medium": "LOW", "high": "MEDIUM"}
BLOCKED_FINISH_REASONS = {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION"}
# google-genai no tiene timeout ni reintentos por defecto.
REQUEST_TIMEOUT_MS = 60_000  # por intento
RETRY_ATTEMPTS = 3  # incluye el intento original; reintenta 408, 429 y 5xx con backoff


@lru_cache
def load_prompt(agent_name: str) -> str:
    path = get_settings().AGENTS_DIR / f"{agent_name}.md"
    if not path.is_file():
        raise AgentResponseError(f"No existe el prompt del agente {agent_name}: {path}")
    return FRONTMATTER_PATTERN.sub("", path.read_text(encoding="utf-8"), count=1).strip()


@lru_cache
def get_client() -> genai.Client:
    return genai.Client(
        api_key=get_settings().GEMINI_API_KEY,
        http_options=types.HttpOptions(
            timeout=REQUEST_TIMEOUT_MS,
            retry_options=types.HttpRetryOptions(attempts=RETRY_ATTEMPTS),
        ),
    )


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
    config = types.GenerateContentConfig(
        system_instruction=load_prompt(agent_name),
        max_output_tokens=max_tokens,  # en Gemini incluye los tokens de thinking
        response_mime_type="application/json",
        thinking_config=types.ThinkingConfig(thinking_level=THINKING_LEVELS[effort]),
    )
    try:
        response = await get_client().aio.models.generate_content(
            model=model, contents=user_content, config=config
        )
    except errors.APIError as error:  # ClientError (4xx, incluye 429) y ServerError (5xx)
        raise ExternalServiceError(
            f"Gemini respondió {error.code} en {agent_name}: {error.message}"
        ) from error
    # Con aiohttp instalado (lo trae edge-tts), google-genai lo usa en vez de httpx para async.
    except (TimeoutError, httpx.TransportError, aiohttp.ClientError) as error:
        raise ExternalServiceError(f"Sin conexión con Gemini en {agent_name}: {error}") from error

    prompt_feedback = response.prompt_feedback
    if prompt_feedback is not None and prompt_feedback.block_reason:
        raise AgentResponseError(
            f"{agent_name}: Gemini bloqueó el prompt ({prompt_feedback.block_reason})"
        )
    if not response.candidates:
        raise AgentResponseError(f"{agent_name}: Gemini no devolvió candidatos")
    finish_reason = response.candidates[0].finish_reason
    finish_reason_name = finish_reason.name if finish_reason is not None else ""
    if finish_reason_name in BLOCKED_FINISH_REASONS:
        raise AgentResponseError(f"{agent_name} rechazó la petición ({finish_reason_name})")
    if finish_reason_name == "MAX_TOKENS":
        raise AgentResponseError(f"{agent_name} se quedó sin tokens (max_tokens={max_tokens})")

    logger.info(f"Agente {agent_name} respondió (response_id={response.response_id})")
    return parse_json_object(response.text or "", agent_name)
