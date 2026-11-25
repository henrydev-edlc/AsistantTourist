"""Tabla messages: un mensaje de WhatsApp procesado por wamid (dedup y log del pipeline)."""

import enum
import uuid

from sqlalchemy import Enum, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base import Base, TimestampMixin


class MessageStatus(enum.StrEnum):
    RECEIVED = "received"
    PROCESSING = "processing"
    NOT_TOURISM = "not_tourism"
    QC_FAILED = "qc_failed"
    SENT = "sent"
    FAILED = "failed"


class Message(TimestampMixin, Base):
    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    wamid: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    phone: Mapped[str] = mapped_column(String(32))
    text: Mapped[str] = mapped_column(Text)
    status: Mapped[MessageStatus] = mapped_column(
        Enum(MessageStatus, name="message_status", values_callable=lambda e: [m.value for m in e]),
        default=MessageStatus.RECEIVED,
        server_default=MessageStatus.RECEIVED.value,
    )
    location: Mapped[str | None] = mapped_column(String(120))
    video_url: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
