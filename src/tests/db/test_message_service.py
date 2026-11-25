"""Tests contra Postgres real (TEST_DATABASE_URL); se saltan si no está definida."""

import uuid

import pytest

from src.core.exceptions import NotFoundError
from src.models.message import MessageStatus
from src.services import message_service


async def test_message_service_register_new_wamid_saves_received(db_session):
    message = await message_service.register_message(db_session, "wamid.1", "52155", "Chiapas")
    assert message is not None and message.status == MessageStatus.RECEIVED


async def test_message_service_duplicate_wamid_returns_none(db_session):
    await message_service.register_message(db_session, "wamid.1", "52155", "Chiapas")
    duplicate = await message_service.register_message(db_session, "wamid.1", "52155", "Chiapas")
    assert duplicate is None


async def test_message_service_update_status_saves_fields(db_session):
    message = await message_service.register_message(db_session, "wamid.1", "52155", "Chiapas")
    await message_service.update_status(
        db_session, message, MessageStatus.SENT, location="Chiapas", video_url="https://cdn/v.mp4"
    )
    saved = await message_service.get_by_wamid(db_session, "wamid.1")
    assert (saved.status, saved.location, saved.video_url) == (
        MessageStatus.SENT,
        "Chiapas",
        "https://cdn/v.mp4",
    )


async def test_message_service_long_error_is_truncated(db_session):
    message = await message_service.register_message(db_session, "wamid.1", "52155", "Chiapas")
    await message_service.update_status(db_session, message, MessageStatus.FAILED, error="x" * 5000)
    assert len(message.error) == 2000


async def test_message_service_unknown_id_raises_not_found(db_session):
    with pytest.raises(NotFoundError):
        await message_service.get_message(db_session, uuid.uuid4())
