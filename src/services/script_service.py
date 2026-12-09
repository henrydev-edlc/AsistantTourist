"""Wrapper de script-writer: lugares + duración → narración."""

import json
import logging

from pydantic import ValidationError

from src.config import DURATION_TOLERANCE_SECONDS, get_settings
from src.core.exceptions import AgentResponseError
from src.core.llm import call_agent
from src.schemas.agents import Place, Script

logger = logging.getLogger(__name__)

AGENT_NAME = "script-writer"


async def write_script(location: str, places: list[Place], duration: int) -> Script:
    payload = {
        "location": location,
        "duration": duration,
        "places": [
            {
                "name": place.name,
                "description": place.description,
                "short_description": place.short_description,
            }
            for place in places
        ],
    }
    data = await call_agent(
        AGENT_NAME,
        user_content=json.dumps(payload, ensure_ascii=False),
        model=get_settings().SCRIPT_MODEL,
        effort="medium",
        max_tokens=4000,
    )
    try:
        script = Script.model_validate(data)
    except ValidationError as error:
        raise AgentResponseError(f"{AGENT_NAME} devolvió un JSON inválido: {error}") from error

    if script.estimated_duration > duration + DURATION_TOLERANCE_SECONDS:
        # No se aborta: compose.sh corta el audio en `duration`.
        logger.warning(
            f"Narración larga para {location}: {script.estimated_duration}s "
            f"({script.word_count} palabras) vs {duration}s"
        )
    return script
