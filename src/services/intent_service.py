"""Wrapper de intent-parser: texto del usuario → Intent validado."""

from pydantic import ValidationError

from src.config import get_settings
from src.core.exceptions import AgentResponseError
from src.core.llm import call_agent
from src.schemas.agents import Intent

AGENT_NAME = "intent-parser"


async def parse_intent(text: str) -> Intent:
    data = await call_agent(
        AGENT_NAME,
        user_content=text,
        model=get_settings().INTENT_MODEL,
        effort="low",
        max_tokens=1000,
    )
    try:
        return Intent.model_validate(data)
    except ValidationError as error:
        raise AgentResponseError(f"{AGENT_NAME} devolvió un JSON inválido: {error}") from error
