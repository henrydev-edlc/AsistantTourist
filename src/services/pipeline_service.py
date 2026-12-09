"""Orquesta los 6 pasos del pipeline para un mensaje y guarda su estado en Supabase.

Después del paso 1 hay dos salidas sin video: `is_tourism: false` (texto de ayuda) e
`intent: route` (enlace de Google Maps con route-planner). El usuario siempre recibe
una respuesta: si algo falla antes de contestarle, se le manda ERROR_REPLY.

Corre en background (BackgroundTasks), así que abre su propia sesión de DB y nunca
lanza excepciones hacia afuera: el webhook ya respondió 200 a Meta.
"""

import logging
import uuid

from src.core.database import async_session_maker
from src.core.exceptions import AppError
from src.models.message import MessageStatus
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

NOT_TOURISM_REPLIES = {
    "greeting": {
        "es": (
            "¡Hola! 👋 Soy tu asistente de viajes por México. Escríbeme un estado o ciudad "
            '(por ejemplo, "Chiapas" o "playas en Oaxaca") y te mando un video con sus '
            'mejores lugares. También puedo darte una ruta: "¿cómo llego de Tuxtla a Palenque?"'
        ),
        "en": (
            "Hi! 👋 I'm your travel assistant for Mexico. Send me a state or city "
            '(for example, "Chiapas" or "beaches in Oaxaca") and I\'ll send you a video of '
            'its best spots. I can also give you directions: "how do I get from Cancún to Tulum?"'
        ),
    },
    "farewell": {
        "es": (
            "¡Con gusto! 🌴 Que tengas un excelente viaje. "
            "Aquí estaré cuando quieras explorar otro destino de México."
        ),
        "en": (
            "You're welcome! 🌴 Have a great trip. "
            "I'll be here whenever you want to explore another destination in Mexico."
        ),
    },
    # Mensajes sin relación con turismo: se explica qué sabe hacer el bot.
    "other": {
        "es": (
            '¡Hola! Escríbeme un estado o ciudad de México (por ejemplo, "Chiapas" o '
            '"playas en Oaxaca") y te mando un video con sus lugares turísticos.'
        ),
        "en": (
            'Hi! Send me a Mexican state or city (for example, "Chiapas" or '
            '"beaches in Oaxaca") and I\'ll send you a video of its top tourist spots.'
        ),
    },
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
ERROR_REPLY = {
    "es": (
        "Lo siento, tuve un problema al preparar tu respuesta. "
        "¿Puedes intentarlo de nuevo en unos minutos?"
    ),
    "en": (
        "Sorry, something went wrong while preparing your answer. "
        "Could you try again in a few minutes?"
    ),
}


async def notify_error(phone: str, language: Language, request_id: str) -> None:
    """Avisa al usuario que algo falló. Nunca lanza: corre dentro de los except del pipeline."""
    try:
        await whatsapp_service.send_text(phone, ERROR_REPLY[language])
    except Exception as error:
        logger.error(f"No se pudo avisar del error al usuario (mensaje {request_id}): {error}")


async def run(message_id: uuid.UUID) -> None:
    request_id = str(message_id)
    async with async_session_maker() as db:
        message = await message_service.get_message(db, message_id)
        await message_service.update_status(db, message, MessageStatus.PROCESSING)
        language: Language = "es"  # hasta que intent-parser diga otra cosa
        has_replied = False  # evita mandar ERROR_REPLY si el usuario ya recibió respuesta
        try:
            # 1. intent-parser
            intent = await intent_service.parse_intent(message.text)
            language = intent.language
            if not intent.is_tourism:
                reply = NOT_TOURISM_REPLIES[intent.kind or "other"][language]
                await whatsapp_service.send_text(message.phone, reply)
                has_replied = True
                await message_service.update_status(
                    db, message, MessageStatus.NOT_TOURISM, error=intent.reason
                )
                return

            # 1b. rama de rutas: route-planner + enlace de Google Maps, sin video
            if intent.intent == "route":
                route = await route_service.plan_route(message.text, language)
                reply = route_service.build_reply(route, language)
                await whatsapp_service.send_text(message.phone, reply)
                has_replied = True
                if route.destination is None:
                    await message_service.update_status(
                        db, message, MessageStatus.FAILED, error="ruta sin destino"
                    )
                else:
                    await message_service.update_status(
                        db, message, MessageStatus.SENT, location=route.destination
                    )
                    logger.info(f"Ruta enviada a {route.destination} (mensaje {request_id})")
                return

            location = intent.location or ""
            target_duration = intent.duration or 0

            # 2. location-matcher
            places = await location_matcher_service.match_places(intent)
            if not places.places:
                await whatsapp_service.send_text(message.phone, NO_PLACES_REPLY[language])
                has_replied = True
                await message_service.update_status(
                    db, message, MessageStatus.FAILED, location=location, error="sin lugares"
                )
                return

            # 3. script-writer
            script = await script_service.write_script(
                location, places.places, target_duration, language
            )

            # 4. video (local): dura lo que el audio de la narración, no target_duration
            video = await video_service.compose_video(
                request_id, places.places, script.narration, language
            )

            # 5. QC antes de que el video salga
            qc_result = await qc_service.check_video(video.path, video.duration)
            if not qc_result.is_pass:
                # El video no sale; se avisa al usuario con el texto de error genérico.
                await notify_error(message.phone, language, request_id)
                has_replied = True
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
            has_replied = True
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
            if not has_replied:
                await notify_error(message.phone, language, request_id)
        except Exception as error:
            logger.exception(f"Error inesperado en el pipeline del mensaje {request_id}")
            await db.rollback()
            await message_service.update_status(
                db, message, MessageStatus.FAILED, error=f"Error inesperado: {error}"
            )
            if not has_replied:
                await notify_error(message.phone, language, request_id)
        finally:
            video_service.cleanup_workdir(request_id)
