"""Webhook de WhatsApp: verificación (GET) y mensajes entrantes (POST)."""

import json
import logging
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import get_settings
from src.core.security import verify_subscription, verify_webhook_signature
from src.dependencies import get_db
from src.schemas.webhook import WebhookPayload
from src.services import message_service, pipeline_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhook", tags=["webhook"])


class WebhookAck(BaseModel):
    status: str
    accepted: int


@router.get("", response_class=PlainTextResponse)
async def verify_webhook(
    mode: Annotated[str | None, Query(alias="hub.mode")] = None,
    token: Annotated[str | None, Query(alias="hub.verify_token")] = None,
    challenge: Annotated[str, Query(alias="hub.challenge")] = "",
) -> str:
    verify_subscription(mode, token, get_settings().WHATSAPP_VERIFY_TOKEN)
    return challenge


@router.post("", response_model=WebhookAck)
async def receive_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    db: Annotated[AsyncSession, Depends(get_db)],
    signature: Annotated[str | None, Header(alias="x-hub-signature-256")] = None,
) -> WebhookAck:
    body = await request.body()
    verify_webhook_signature(body, signature, get_settings().WHATSAPP_APP_SECRET)

    # Con firma válida siempre 200, aunque el payload no sirva, para que Meta no reintente.
    try:
        payload = WebhookPayload.model_validate(json.loads(body))
    except (json.JSONDecodeError, ValidationError) as error:
        logger.warning(f"Payload de webhook ignorado: {error}")
        return WebhookAck(status="ignored", accepted=0)

    accepted = 0
    for incoming in payload.text_messages():
        message = await message_service.register_message(
            db, wamid=incoming.id, phone=incoming.sender or "", text=incoming.text.body
        )
        if message is not None:
            background_tasks.add_task(pipeline_service.run, message.id)
            accepted += 1
    return WebhookAck(status="ok", accepted=accepted)
