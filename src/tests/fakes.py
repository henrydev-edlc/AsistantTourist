"""Respuestas falsas de Claude para los tests de los wrappers."""

from types import SimpleNamespace


def claude_response(text: str, stop_reason: str = "end_turn") -> SimpleNamespace:
    return SimpleNamespace(
        stop_reason=stop_reason,
        content=[SimpleNamespace(type="text", text=text)],
        _request_id="req_test",
    )
