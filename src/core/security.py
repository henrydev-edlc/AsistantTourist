"""Seguridad del webhook de Meta: firma x-hub-signature-256 y verify token."""

import hashlib
import hmac

from src.core.exceptions import InvalidSignatureError, InvalidVerifyTokenError

SIGNATURE_PREFIX = "sha256="


def verify_webhook_signature(body: bytes, signature_header: str | None, app_secret: str) -> None:
    """Lanza InvalidSignatureError si la firma falta o no coincide con el HMAC del body."""
    if not signature_header or not signature_header.startswith(SIGNATURE_PREFIX):
        raise InvalidSignatureError("Firma ausente o con formato inválido")

    expected = hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
    received = signature_header.removeprefix(SIGNATURE_PREFIX)
    if not hmac.compare_digest(expected, received):
        raise InvalidSignatureError("Firma inválida")


def verify_subscription(mode: str | None, token: str | None, expected_token: str) -> None:
    """Verificación de GET /webhook. Lanza InvalidVerifyTokenError si no coincide."""
    if mode != "subscribe" or token is None or not hmac.compare_digest(token, expected_token):
        raise InvalidVerifyTokenError("Verify token inválido")
