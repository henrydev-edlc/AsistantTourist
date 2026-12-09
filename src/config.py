"""Configuración de la app: variables de entorno y constantes del pipeline."""

from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # WhatsApp Cloud API (Meta)
    WHATSAPP_TOKEN: str
    WHATSAPP_PHONE_ID: str
    WHATSAPP_APP_SECRET: str
    WHATSAPP_VERIFY_TOKEN: str
    WHATSAPP_API_VERSION: str = "v21.0"

    # API de Gemini
    GEMINI_API_KEY: str
    INTENT_MODEL: str = "gemini-3.5-flash-lite"  # flash gratuito: solo 20 peticiones al día
    MATCHER_MODEL: str = "gemini-3.5-flash-lite"
    SCRIPT_MODEL: str = "gemini-3.5-flash-lite"
    ROUTE_MODEL: str = "gemini-3.5-flash-lite"

    # Clips de stock: se necesita al menos una key. Si hay de Pexels, se usa Pexels.
    PEXELS_API_KEY: str = ""
    PIXABAY_API_KEY: str = ""

    # Cloudflare R2
    R2_BUCKET: str
    R2_ACCOUNT_ID: str
    R2_PUBLIC_BUCKET: str
    R2_ACCESS_KEY_ID: str
    R2_SECRET_ACCESS_KEY: str

    # Supabase Postgres (postgresql+asyncpg://...)
    DATABASE_URL: str

    # Pipeline
    TTS_VOICE_ES: str = "es-MX-DaliaNeural"
    TTS_VOICE_EN: str = "en-US-ChristopherNeural"
    WORK_DIR: Path = Path("/tmp/clips")
    AGENTS_DIR: Path = PROJECT_ROOT / ".claude" / "agents"
    COMPOSE_SCRIPT: Path = PROJECT_ROOT / "scripts" / "compose.sh"

    @model_validator(mode="after")
    def require_stock_video_key(self) -> "Settings":
        if not (self.PEXELS_API_KEY or self.PIXABAY_API_KEY):
            raise ValueError("Falta PEXELS_API_KEY o PIXABAY_API_KEY (se necesita al menos una)")
        return self


# Límites del pipeline (docs/pipeline.md)
MIN_COUNT, MAX_COUNT, DEFAULT_COUNT = 1, 5, 5
# El video dura entre 35 y 45 s: el audio de la narración + AUDIO_TAIL_SECONDS, mínimo 35 s.
MIN_DURATION, MAX_DURATION, DEFAULT_DURATION = 35, 45, 35
AUDIO_TAIL_SECONDS = 1.0
MAX_AUDIO_SECONDS = MAX_DURATION - AUDIO_TAIL_SECONDS
# Palabras por segundo medidas con Edge TTS (es-MX-DaliaNeural, en-US-ChristopherNeural).
WORDS_PER_SECOND = {"es": 2.55, "en": 2.3}
MAX_TTS_SPEEDUP_PERCENT = 15  # si el audio pasa de MAX_AUDIO_SECONDS, se acelera la voz hasta aquí
DURATION_TOLERANCE_SECONDS = 3.0
MAX_VIDEO_BYTES = 16 * 1024 * 1024
MIN_VIDEO_BYTES = 1024 * 1024
VIDEO_WIDTH, VIDEO_HEIGHT = 1080, 1920
REENCODE_CRF = 28
FALLBACK_PEXELS_KEYWORD = "travel mexico"


@lru_cache
def get_settings() -> Settings:
    return Settings()
