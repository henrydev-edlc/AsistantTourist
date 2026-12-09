"""Wrapper de script-writer: lugares + duración → narración."""

import json
import logging

from pydantic import ValidationError

from src.config import DURATION_TOLERANCE_SECONDS, MAX_DURATION, get_settings
from src.core.exceptions import AgentResponseError
from src.core.llm import call_agent
from src.schemas.agents import Language, Place, Script

logger = logging.getLogger(__name__)

AGENT_NAME = "script-writer"


async def write_script(
    location: str, places: list[Place], duration: int, language: Language = "es"
) -> Script:
    """`duration` es la meta; el video final dura lo que dure el audio de la narración."""
    payload = {
        "location": location,
        "duration": duration,
        "language": language,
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

    if script.estimated_duration > MAX_DURATION + DURATION_TOLERANCE_SECONDS:
        # No se aborta ni se corta: el video se alarga al audio, pero puede pasar de 16MB.
        logger.warning(
            f"Narración larga para {location}: {script.estimated_duration}s "
            f"({script.word_count} palabras), meta {duration}s"
        )
    return script
