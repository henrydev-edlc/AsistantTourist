"""Salidas de los 4 agentes LLM. Los wrappers en services/ validan contra estos schemas."""

from typing import Literal, get_args

from pydantic import BaseModel, Field, field_validator, model_validator

from src.config import (
    DEFAULT_COUNT,
    DEFAULT_DURATION,
    MAX_COUNT,
    MAX_DURATION,
    MIN_COUNT,
    MIN_DURATION,
)

Language = Literal["es", "en"]
IntentKind = Literal["video", "route"]
NonTourismKind = Literal["greeting", "farewell", "other"]
TransportMode = Literal["driving", "transit", "bicycling", "walking"]
PlaceType = Literal["natural", "cultural", "gastronómico", "general"]
PlaceCategory = Literal["arqueológico", "natural", "urbano", "gastronómico", "histórico"]
CATEGORY_ALIASES = {
    "cultural": "histórico",
    "religioso": "histórico",
    "colonial": "histórico",
    "arqueologico": "arqueológico",
    "gastronomico": "gastronómico",
    "historico": "histórico",
    "playa": "natural",
    "aventura": "natural",
}


def clamp(value: int, minimum: int, maximum: int) -> int:
    return max(minimum, min(maximum, value))


class Intent(BaseModel):
    """Salida de intent-parser. count y duration se ajustan a los límites del pipeline."""

    is_tourism: bool
    location: str | None = None
    type: PlaceType | None = None
    count: int | None = None
    duration: int | None = None
    reason: str | None = None
    language: Language = "es"
    intent: IntentKind = "video"
    kind: NonTourismKind | None = None

    @field_validator("kind", mode="before")
    @classmethod
    def normalize_kind(cls, value: object) -> str | None:
        """Un tipo desconocido es "other"; vacío o ausente queda en None."""
        if not isinstance(value, str) or not value.strip():
            return None
        kind = value.strip().lower()
        return kind if kind in get_args(NonTourismKind) else "other"

    @field_validator("intent", mode="before")
    @classmethod
    def normalize_intent(cls, value: object) -> str:
        """Solo "route" activa la rama de rutas; cualquier otro valor es "video"."""
        return "route" if isinstance(value, str) and value.strip().lower() == "route" else "video"

    @field_validator("language", mode="before")
    @classmethod
    def normalize_language(cls, value: object) -> str:
        """Español por defecto: cualquier valor que no sea "en" se toma como "es"."""
        return "en" if isinstance(value, str) and value.strip().lower() == "en" else "es"

    @model_validator(mode="after")
    def apply_defaults_and_limits(self) -> "Intent":
        if not self.is_tourism:
            self.intent = "video"
            self.kind = self.kind or "other"
            return self
        self.kind = None
        if self.intent == "route":
            # route-planner extrae el destino del texto; aquí no hace falta location.
            return self
        if not self.location:
            self.is_tourism = False
            self.kind = "other"
            self.reason = self.reason or "sin ubicación"
            return self
        self.type = self.type or "general"
        self.count = clamp(self.count or DEFAULT_COUNT, MIN_COUNT, MAX_COUNT)
        self.duration = clamp(self.duration or DEFAULT_DURATION, MIN_DURATION, MAX_DURATION)
        return self


class Place(BaseModel):
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    short_description: str | None = None
    category: PlaceCategory
    keywords_pexels: list[str] = Field(min_length=1, max_length=3)

    @field_validator("category", mode="before")
    @classmethod
    def normalize_category(cls, value: object) -> str:
        """Una categoría fuera de la lista no tumba el pipeline: se mapea a la más cercana."""
        category = value.strip().lower() if isinstance(value, str) else ""
        if category in get_args(PlaceCategory):
            return category
        return CATEGORY_ALIASES.get(category, "urbano")

    @field_validator("keywords_pexels")
    @classmethod
    def strip_keywords(cls, keywords: list[str]) -> list[str]:
        cleaned = [keyword.strip() for keyword in keywords if keyword.strip()]
        if not cleaned:
            raise ValueError("keywords_pexels vacías")
        return cleaned


class Places(BaseModel):
    """Salida de location-matcher."""

    location: str | None
    places: list[Place]
    warning: str | None = None


class Script(BaseModel):
    """Salida de script-writer. word_count se recalcula del texto; estimated_duration lo
    calcula script_service con la velocidad de la voz del idioma."""

    narration: str = Field(min_length=1)
    word_count: int = 0
    estimated_duration: float = 0.0

    @model_validator(mode="after")
    def recalculate_word_count(self) -> "Script":
        self.word_count = len(self.narration.split())
        return self


class Route(BaseModel):
    """Salida de route-planner. La URL de Google Maps y el texto se arman en route_service."""

    origin: str | None = None
    destination: str | None = None
    transport_mode: TransportMode = "driving"

    @field_validator("origin", "destination", mode="before")
    @classmethod
    def blank_to_none(cls, value: object) -> object:
        return (value.strip() or None) if isinstance(value, str) else value

    @field_validator("transport_mode", mode="before")
    @classmethod
    def normalize_mode(cls, value: object) -> str:
        """Un modo desconocido o vacío se toma como "driving"."""
        mode = value.strip().lower() if isinstance(value, str) else ""
        return mode if mode in get_args(TransportMode) else "driving"
