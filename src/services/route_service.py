"""Wrapper de route-planner: mensaje "cómo llego a…" → origen, destino y modo.

El agente solo extrae datos; la URL de Google Maps y el texto se arman aquí, para que
la URL quede bien codificada (acentos, comas) y la respuesta salga en el idioma del usuario.
"""

import json
from urllib.parse import urlencode

from pydantic import ValidationError

from src.config import get_settings
from src.core.exceptions import AgentResponseError
from src.core.llm import call_agent
from src.schemas.agents import Language, Route

AGENT_NAME = "route-planner"
MAPS_DIRECTIONS_URL = "https://www.google.com/maps/dir/"

MODE_LABELS = {
    "es": {
        "driving": "🚗 En auto",
        "transit": "🚌 En transporte público",
        "bicycling": "🚲 En bicicleta",
        "walking": "🚶 Caminando",
    },
    "en": {
        "driving": "🚗 By car",
        "transit": "🚌 By public transport",
        "bicycling": "🚲 By bike",
        "walking": "🚶 On foot",
    },
}
FROM_HERE = {"es": "Tu ubicación", "en": "Your location"}
ROUTE_REPLY = {
    "es": (
        "🗺️ Ruta: {origin} → {destination}\n{mode}\n\n"
        "Abre tu ruta en Google Maps: {url}\n\n"
        "Ahí verás tiempos, distancias y tráfico en tiempo real."
    ),
    "en": (
        "🗺️ Route: {origin} → {destination}\n{mode}\n\n"
        "Open your route in Google Maps: {url}\n\n"
        "You'll see times, distances and live traffic there."
    ),
}
NO_ROUTE_REPLY = {
    "es": (
        "No entendí a dónde quieres ir. Escríbeme algo como "
        '"¿Cómo llego de Tuxtla a Palenque en camión?"'
    ),
    "en": (
        "I couldn't tell where you want to go. Try something like "
        '"How do I get from Cancún to Tulum by bus?"'
    ),
}


async def plan_route(text: str, language: Language) -> Route:
    data = await call_agent(
        AGENT_NAME,
        user_content=json.dumps({"text": text, "language": language}, ensure_ascii=False),
        model=get_settings().ROUTE_MODEL,
        effort="low",
        max_tokens=1000,
    )
    try:
        return Route.model_validate(data)
    except ValidationError as error:
        raise AgentResponseError(f"{AGENT_NAME} devolvió un JSON inválido: {error}") from error


def build_maps_url(route: Route) -> str:
    """URL de Google Maps Directions. Sin origin, Maps usa o pide la ubicación del usuario."""
    params = {"api": "1"}
    if route.origin:
        params["origin"] = route.origin
    params["destination"] = route.destination or ""
    params["travelmode"] = route.transport_mode
    return f"{MAPS_DIRECTIONS_URL}?{urlencode(params)}"


def build_reply(route: Route, language: Language) -> str:
    """Texto para WhatsApp: el enlace de la ruta, o NO_ROUTE_REPLY si no hay destino."""
    if route.destination is None:
        return NO_ROUTE_REPLY[language]
    return format_route_reply(route, build_maps_url(route), language)


def format_route_reply(route: Route, url: str, language: Language) -> str:
    return ROUTE_REPLY[language].format(
        origin=route.origin or FROM_HERE[language],
        destination=route.destination,
        mode=MODE_LABELS[language][route.transport_mode],
        url=url,
    )
