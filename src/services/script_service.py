"""Wrapper de script-writer: lugares + duración → narración."""

import json
import logging

from pydantic import ValidationError

from src.config import (
    MAX_AUDIO_SECONDS,
    MAX_TTS_SPEEDUP_PERCENT,
    WORDS_PER_SECOND,
    get_settings,
)
from src.core.exceptions import AgentResponseError
from src.core.llm import call_agent
from src.schemas.agents import Language, Place, Script
from src.utils.text import trim_to_last_sentence

logger = logging.getLogger(__name__)

AGENT_NAME = "script-writer"


async def request_script(payload: dict) -> Script:
    data = await call_agent(
        AGENT_NAME,
        user_content=json.dumps(payload, ensure_ascii=False),
        model=get_settings().SCRIPT_MODEL,
        effort="medium",
        max_tokens=4000,
    )
    try:
        return Script.model_validate(data)
    except ValidationError as error:
        raise AgentResponseError(f"{AGENT_NAME} devolvió un JSON inválido: {error}") from error


def get_word_limits(duration: int, language: Language) -> tuple[int, int]:
    """(palabras objetivo, palabras máximas) para la voz del idioma.

    El máximo es lo que cabe en MAX_AUDIO_SECONDS (44 s), para que el video no pase de 45 s.
    """
    words_per_second = WORDS_PER_SECOND[language]
    max_words = int(MAX_AUDIO_SECONDS * words_per_second)
    return min(round(duration * words_per_second), max_words), max_words


async def write_script(
    location: str, places: list[Place], duration: int, language: Language = "es"
) -> Script:
    """`duration` es la meta; el video final dura lo que dure el audio (35-45 s)."""
    target_words, max_words = get_word_limits(duration, language)
    payload = {
        "location": location,
        "duration": duration,
        "language": language,
        "target_words": target_words,
        "max_words": max_words,
        # Apertura y cierre ≈ 10 palabras; el resto se reparte entre los lugares.
        "words_per_place": max(8, (target_words - 10) // max(len(places), 1)),
        "places": [
            {
                "name": place.name,
                "description": place.description,
                "short_description": place.short_description,
            }
            for place in places
        ],
    }
    script = await request_script(payload)
    if script.word_count > max_words:
        # Se pide una sola reescritura más corta: recortar quitaría lugares del final y el
        # audio ya no coincidiría con los clips.
        logger.warning(
            f"Narración larga para {location}: {script.word_count} palabras "
            f"(máximo {max_words}); se pide una más corta"
        )
        payload["previous_word_count"] = script.word_count
        script = await request_script(payload)

    # Hasta +15% de palabras cabe acelerando la voz (video_service). Más que eso se recorta
    # en la última oración completa, nunca a media frase.
    speedup_limit = int(max_words * (1 + MAX_TTS_SPEEDUP_PERCENT / 100))
    if script.word_count > speedup_limit:
        trimmed = trim_to_last_sentence(script.narration, speedup_limit)
        logger.warning(
            f"Narración larga para {location} tras reescribir: {script.word_count} palabras; "
            + ("se recorta a la última oración completa" if trimmed else "sin punto para recortar")
        )
        if trimmed:
            script = Script(narration=trimmed)
    script.estimated_duration = round(script.word_count / WORDS_PER_SECOND[language], 1)
    return script
