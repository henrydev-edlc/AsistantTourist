"""Wrapper de location-matcher: Intent → lugares con keywords_pexels."""

import logging

from pydantic import ValidationError

from src.config import get_settings
from src.core.exceptions import AgentResponseError
from src.core.llm import call_agent
from src.schemas.agents import Intent, Places

logger = logging.getLogger(__name__)

AGENT_NAME = "location-matcher"


async def match_places(intent: Intent) -> Places:
    """Devuelve entre 1 y intent.count lugares. Lanza AgentResponseError si no hay ninguno."""
    data = await call_agent(
        AGENT_NAME,
        user_content=intent.model_dump_json(),
        model=get_settings().MATCHER_MODEL,
        effort="medium",
        max_tokens=4000,
    )
    try:
        result = Places.model_validate(data)
    except ValidationError as error:
        raise AgentResponseError(f"{AGENT_NAME} devolvió un JSON inválido: {error}") from error

    if not result.places:
        raise AgentResponseError(f"{AGENT_NAME} no devolvió lugares para {intent.location}")
    if intent.count is not None and len(result.places) > intent.count:
        result.places = result.places[: intent.count]
    if result.warning:
        logger.warning(f"{AGENT_NAME} para {intent.location}: {result.warning}")
    return result
