"""Importa todos los models para que Base.metadata los conozca (Alembic los necesita)."""

from src.models.base import Base
from src.models.location import Location
from src.models.message import Message, MessageStatus

__all__ = ["Base", "Location", "Message", "MessageStatus"]
