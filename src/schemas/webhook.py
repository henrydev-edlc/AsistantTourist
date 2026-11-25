"""Payload del webhook de WhatsApp Cloud API. Solo se modelan los campos que se usan."""

from pydantic import BaseModel, ConfigDict, Field


class MetaModel(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)


class TextBody(MetaModel):
    body: str


class IncomingMessage(MetaModel):
    id: str  # wamid
    sender: str | None = Field(default=None, alias="from")
    type: str
    text: TextBody | None = None


class ChangeValue(MetaModel):
    messages: list[IncomingMessage] = []


class Change(MetaModel):
    field: str
    value: ChangeValue


class Entry(MetaModel):
    changes: list[Change] = []


class WebhookPayload(MetaModel):
    object: str
    entry: list[Entry] = []

    def text_messages(self) -> list[IncomingMessage]:
        """Mensajes de texto con remitente. Ignora estados de entrega, imágenes, etc."""
        return [
            message
            for entry in self.entry
            for change in entry.changes
            if change.field == "messages"
            for message in change.value.messages
            if message.type == "text" and message.text and message.sender
        ]
