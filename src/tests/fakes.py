"""Respuestas falsas de Gemini para los tests de los wrappers."""

from types import SimpleNamespace


def gemini_response(
    text: str,
    finish_reason: str = "STOP",
    block_reason: str | None = None,
) -> SimpleNamespace:
    candidates = (
        [] if block_reason else [SimpleNamespace(finish_reason=SimpleNamespace(name=finish_reason))]
    )
    return SimpleNamespace(
        text=text,
        candidates=candidates,
        prompt_feedback=SimpleNamespace(block_reason=block_reason),
        response_id="resp_test",
    )
