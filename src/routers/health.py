"""Health checks: vida de la app y conexión a Supabase."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from src.dependencies import get_db

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get("/health/ready", response_model=HealthResponse)
async def health_ready(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> HealthResponse | JSONResponse:
    try:
        await db.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        logger.error(f"Readiness: la DB no responde: {error}")
        return JSONResponse(status_code=503, content={"status": "db_unavailable"})
    return HealthResponse(status="ok")
