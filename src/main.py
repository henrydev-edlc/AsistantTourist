"""App FastAPI: routers y handler global de excepciones."""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from src.core.exceptions import AppError
from src.routers import health, locations, webhook

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(title="Asistente Turístico", version="0.1.0")

app.include_router(health.router)
app.include_router(webhook.router)
app.include_router(locations.router)


@app.exception_handler(AppError)
async def handle_app_error(request: Request, error: AppError) -> JSONResponse:
    if error.status_code >= 500:
        logger.error(f"{request.method} {request.url.path} falló: {error.message}")
    return JSONResponse(status_code=error.status_code, content={"detail": error.message})
