"""Lugares curados, solo lectura. Su uso en el MVP está por decidir (ADR-002)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.dependencies import get_db
from src.schemas.location import LocationResponse
from src.services import location_service
from src.utils.pagination import Page, PaginationParams

router = APIRouter(prefix="/locations", tags=["locations"])


@router.get("", response_model=Page[LocationResponse])
async def list_locations(
    db: Annotated[AsyncSession, Depends(get_db)],
    pagination: Annotated[PaginationParams, Query()],
    state: Annotated[str | None, Query()] = None,
) -> Page[LocationResponse]:
    items, total = await location_service.list_locations(
        db, state, pagination.limit, pagination.offset
    )
    return Page[LocationResponse](
        items=[LocationResponse.model_validate(item) for item in items],
        total=total,
        limit=pagination.limit,
        offset=pagination.offset,
    )
