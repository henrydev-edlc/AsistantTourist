"""Orquesta los 6 pasos del pipeline para un mensaje y guarda su estado en Supabase.

Corre en background (BackgroundTasks), así que abre su propia sesión de DB y nunca
lanza excepciones hacia afuera: el webhook ya respondió 200 a Meta.
"""

import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import async_session_maker
from src.core.exceptions import AppError
from src.models.message import Message, MessageStatus
from src.schemas.agents import Language
from src.services import (
    intent_service,
    location_matcher_service,
    message_service,
    qc_service,
    route_service,
    script_service,
    video_service,
    whatsapp_service,
)

logger = logging.getLogger(__name__)

NOT_TOURISM_REPLY = {
    "es": (
        '¡Hola! Escríbeme un estado o ciudad de México (por ejemplo, "Chiapas" o '
        '"playas en Oaxaca") y te mando un video con sus lugares turísticos.'
    ),
    "en": (
        'Hi! Send me a Mexican state or city (for example, "Chiapas" or '
        '"beaches in Oaxaca") and I\'ll send you a video of its top tourist spots.'
    ),
}
NO_PLACES_REPLY = {
    "es": (
        "Lo siento, no encontré lugares turísticos para ese destino. "
        "¿Podrías intentar con otra ciudad o estado de México?"
    ),
    "en": (
        "Sorry, I couldn't find tourist spots for that destination. "
        "Could you try another city or state in Mexico?"
    ),
}


async def send_route(db: AsyncSession, message: Message, language: Language) -> None:
    """Rama de rutas: route-planner extrae origen/destino y se responde con un enlace de Maps."""
    route = await route_service.plan_route(message.text, language)
    if route.destination is None:
        await whatsapp_service.send_text(message.phone, route_service.NO_ROUTE_REPLY[language])
        await message_service.update_status(
            db, message, MessageStatus.FAILED, error="ruta sin destino"
        )
        return
    reply = route_service.format_route_reply(route, route_service.build_maps_url(route), language)
    await whatsapp_service.send_text(message.phone, reply)
    await message_service.update_status(db, message, MessageStatus.SENT, location=route.destination)
    logger.info(f"Ruta enviada a {route.destination} (mensaje {message.id})")


async def run(message_id: uuid.UUID) -> None:
    request_id = str(message_id)
    async with async_session_maker() as db:
        message = await message_service.get_message(db, message_id)
        await message_service.update_status(db, message, MessageStatus.PROCESSING)
        try:
            # 1. intent-parser
            intent = await intent_service.parse_intent(message.text)
            if not intent.is_tourism:
                await whatsapp_service.send_text(message.phone, NOT_TOURISM_REPLY[intent.language])
                await message_service.update_status(
                    db, message, MessageStatus.NOT_TOURISM, error=intent.reason
                )
                return
            if intent.intent == "route":
                await send_route(db, message, intent.language)
                return

            location = intent.location or ""
            target_duration = intent.duration or 0

            # 2. location-matcher
            places = await location_matcher_service.match_places(intent)
            if not places.places:
                await whatsapp_service.send_text(message.phone, NO_PLACES_REPLY[intent.language])
                await message_service.update_status(
                    db, message, MessageStatus.FAILED, location=location, error="sin lugares"
                )
                return

            # 3. script-writer
            script = await script_service.write_script(
                location, places.places, target_duration, intent.language
            )

            # 4. video (local): dura lo que el audio de la narración, no target_duration
            video = await video_service.compose_video(
                request_id, places.places, script.narration, intent.language
            )

            # 5. QC antes de que el video salga
            qc_result = await qc_service.check_video(video.path, video.duration)
            if not qc_result.is_pass:
                # Qué responderle al usuario está pendiente de decidir: por ahora nada.
                await message_service.update_status(
                    db,
                    message,
                    MessageStatus.QC_FAILED,
                    location=location,
                    error=qc_result.reason,
                )
                return

            # 4b. subida a R2 y 6. envío
            video_url = await video_service.upload_video(video.path, f"{request_id}.mp4")
            await whatsapp_service.send_video(message.phone, video_url)
            await message_service.update_status(
                db, message, MessageStatus.SENT, location=location, video_url=video_url
            )
            logger.info(f"Video enviado para {location} (mensaje {request_id})")

        except AppError as error:
            logger.error(f"Pipeline falló para mensaje {request_id}: {error.message}")
            await db.rollback()
            await message_service.update_status(
                db, message, MessageStatus.FAILED, error=error.message
            )
        except Exception as error:
            logger.exception(f"Error inesperado en el pipeline del mensaje {request_id}")
            await db.rollback()
            await message_service.update_status(
                db, message, MessageStatus.FAILED, error=f"Error inesperado: {error}"
            )
        finally:
            video_service.cleanup_workdir(request_id)
