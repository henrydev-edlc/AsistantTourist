"""Consulta de lugares curados (tabla locations; su uso en el MVP está por decidir)."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.location import Location


async def list_locations(
    db: AsyncSession, state: str | None, limit: int, offset: int
) -> tuple[list[Location], int]:
    """Lugares filtrados por estado (sin distinguir mayúsculas) y el total sin paginar."""
    query = select(Location)
    if state:
        query = query.where(func.lower(Location.state) == state.lower())

    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    result = await db.execute(query.order_by(Location.name).limit(limit).offset(offset))
    return list(result.scalars().all()), total or 0
