"""Mensajes de WhatsApp en la tabla messages: dedup por wamid, alta y estado."""

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.exceptions import NotFoundError
from src.models.message import Message, MessageStatus

logger = logging.getLogger(__name__)


async def get_by_wamid(db: AsyncSession, wamid: str) -> Message | None:
    result = await db.execute(select(Message).where(Message.wamid == wamid))
    return result.scalar_one_or_none()


async def register_message(db: AsyncSession, wamid: str, phone: str, text: str) -> Message | None:
    """Guarda el mensaje si su wamid es nuevo. Devuelve None si ya se había procesado."""
    if await get_by_wamid(db, wamid) is not None:
        logger.info(f"wamid duplicado, se ignora: {wamid}")
        return None

    message = Message(wamid=wamid, phone=phone, text=text, status=MessageStatus.RECEIVED)
    db.add(message)
    try:
        await db.commit()
    except IntegrityError:
        # Dos reenvíos de Meta llegaron a la vez: el otro ganó la carrera.
        await db.rollback()
        logger.info(f"wamid duplicado (carrera), se ignora: {wamid}")
        return None
    await db.refresh(message)
    return message


async def get_message(db: AsyncSession, message_id: uuid.UUID) -> Message:
    message = await db.get(Message, message_id)
    if message is None:
        raise NotFoundError(f"No existe el mensaje {message_id}")
    return message


async def update_status(
    db: AsyncSession,
    message: Message,
    status: MessageStatus,
    *,
    location: str | None = None,
    video_url: str | None = None,
    error: str | None = None,
) -> None:
    message.status = status
    if location is not None:
        message.location = location
    if video_url is not None:
        message.video_url = video_url
    if error is not None:
        message.error = error[:2000]
    await db.commit()
