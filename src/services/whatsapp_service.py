"""Paso 6: envío por WhatsApp Cloud API. WhatsApp descarga el video desde la URL de R2."""

import asyncio
import logging

import httpx

from src.config import get_settings
from src.core.exceptions import ExternalServiceError

logger = logging.getLogger(__name__)

RATE_LIMIT_WAIT_SECONDS = 30
MEXICO_MOBILE_PREFIX = "521"


def normalize_recipient(phone: str) -> str:
    """Quita el 1 de los celulares de México: llegan como 521XXXXXXXXXX y Meta solo
    acepta enviarles como 52XXXXXXXXXX (si no, error 131030 en números de prueba)."""
    if phone.startswith(MEXICO_MOBILE_PREFIX) and len(phone) == 13:
        return "52" + phone[3:]
    return phone


async def send_message(payload: dict) -> str:
    """Envía el payload a /messages y devuelve el wamid. Reintenta 1 vez si hay 429."""
    settings = get_settings()
    url = (
        f"https://graph.facebook.com/{settings.WHATSAPP_API_VERSION}/"
        f"{settings.WHATSAPP_PHONE_ID}/messages"
    )
    headers = {"Authorization": f"Bearer {settings.WHATSAPP_TOKEN}"}
    body = {"messaging_product": "whatsapp", **payload}

    async with httpx.AsyncClient(timeout=30) as client:
        for attempt in range(2):
            try:
                response = await client.post(url, json=body, headers=headers)
            except httpx.HTTPError as error:
                raise ExternalServiceError(f"Sin conexión con WhatsApp: {error}") from error
            if response.status_code == 429 and attempt == 0:
                logger.warning(f"WhatsApp 429; reintento en {RATE_LIMIT_WAIT_SECONDS}s")
                await asyncio.sleep(RATE_LIMIT_WAIT_SECONDS)
                continue
            break

    if response.status_code != 200:
        detail = response.json().get("error", {}).get("message", response.text[:200])
        raise ExternalServiceError(f"WhatsApp respondió {response.status_code}: {detail}")
    return response.json()["messages"][0]["id"]


async def send_video(phone: str, video_url: str) -> str:
    return await send_message(
        {"to": normalize_recipient(phone), "type": "video", "video": {"link": video_url}}
    )


async def send_text(phone: str, text: str) -> str:
    return await send_message(
        {"to": normalize_recipient(phone), "type": "text", "text": {"body": text}}
    )
