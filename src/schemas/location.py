"""Schemas del recurso locations."""

from pydantic import BaseModel, ConfigDict


class LocationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    state: str
    category: str
    description: str
    keywords_pexels: list[str]
