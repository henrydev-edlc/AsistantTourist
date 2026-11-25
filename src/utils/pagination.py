"""Paginación por limit/offset para endpoints de listado."""

from pydantic import BaseModel, Field


class PaginationParams(BaseModel):
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class Page[ItemType](BaseModel):
    items: list[ItemType]
    total: int
    limit: int
    offset: int
