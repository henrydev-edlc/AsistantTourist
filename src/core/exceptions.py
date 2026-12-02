"""Excepciones de dominio. Los services las lanzan; main.py las traduce a status HTTP."""


class AppError(Exception):
    """Error base de la app. `status_code` es el que usa el handler global."""

    status_code: int = 500

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(AppError):
    status_code = 404


class InvalidSignatureError(AppError):
    status_code = 401


class InvalidVerifyTokenError(AppError):
    status_code = 403


class AgentResponseError(AppError):
    """Un agente LLM devolvió algo que no es JSON válido o no cumple el schema."""

    status_code = 502


class ExternalServiceError(AppError):
    """Falló Pexels/Pixabay, R2, WhatsApp u otra API externa."""

    status_code = 502


class VideoGenerationError(AppError):
    """Falló TTS, Whisper o FFmpeg al generar el video."""
