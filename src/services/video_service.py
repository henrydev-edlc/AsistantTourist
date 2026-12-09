"""Paso 4: clips de Pexels o Pixabay + Edge TTS + Whisper + scripts/compose.sh, y subida a R2.

Se divide en dos funciones para que el QC (paso 5) revise el MP4 local antes de subirlo:
`compose_video()` deja el MP4 en el workdir y `upload_video()` lo sube y da la URL pública.
"""

import asyncio
import logging
import shutil
from dataclasses import dataclass
from pathlib import Path

import httpx

from src.config import (
    AUDIO_TAIL_SECONDS,
    FALLBACK_PEXELS_KEYWORD,
    MAX_VIDEO_BYTES,
    REENCODE_CRF,
    get_settings,
)
from src.core.exceptions import ExternalServiceError, VideoGenerationError
from src.schemas.agents import Language, Place
from src.utils.process import run_command

logger = logging.getLogger(__name__)

PEXELS_SEARCH_URL = "https://api.pexels.com/videos/search"
PIXABAY_SEARCH_URL = "https://pixabay.com/api/videos/"
PIXABAY_RENDITIONS = ("medium", "small", "large", "tiny")  # en orden de preferencia
OUTPUT_NAME = "output.mp4"


@dataclass
class ComposedVideo:
    path: Path
    clips_used: int
    has_captions: bool
    duration: float  # segundos del MP4: audio de la narración + AUDIO_TAIL_SECONDS


def get_workdir(request_id: str) -> Path:
    return get_settings().WORK_DIR / request_id


def cleanup_workdir(request_id: str) -> None:
    """Borra solo el workdir de esta petición; otras pueden estar corriendo."""
    shutil.rmtree(get_workdir(request_id), ignore_errors=True)


async def search_pexels_clip(client: httpx.AsyncClient, keyword: str) -> str | None:
    """URL de un clip vertical para la keyword, o None si no hay resultados."""
    response = await client.get(
        PEXELS_SEARCH_URL,
        params={"query": keyword, "orientation": "portrait", "per_page": 1, "size": "small"},
        headers={"Authorization": get_settings().PEXELS_API_KEY},
    )
    if response.status_code != 200:
        logger.error(f"Pexels respondió {response.status_code} para {keyword!r}")
        return None
    videos = response.json().get("videos") or []
    if not videos:
        return None
    files = videos[0].get("video_files") or []
    portrait = [file for file in files if file.get("height", 0) >= file.get("width", 0)]
    chosen = (portrait or files or [None])[0]
    return chosen.get("link") if chosen else None


async def search_pixabay_clip(client: httpx.AsyncClient, keyword: str) -> str | None:
    """URL de un clip para la keyword (vertical si hay), o None si no hay resultados.

    Pixabay no filtra por orientación: se piden varios resultados y se prefiere el primero
    vertical. Si todos son horizontales, compose.sh los ajusta a 1080x1920 con franjas.
    """
    response = await client.get(
        PIXABAY_SEARCH_URL,
        params={
            "key": get_settings().PIXABAY_API_KEY,
            "q": keyword[:100],
            "per_page": 20,
            "safesearch": "true",
        },
    )
    if response.status_code != 200:
        logger.error(f"Pixabay respondió {response.status_code} para {keyword!r}")
        return None
    candidates = []
    for hit in response.json().get("hits") or []:
        renditions = hit.get("videos") or {}
        for size in PIXABAY_RENDITIONS:
            rendition = renditions.get(size) or {}
            if rendition.get("url"):
                candidates.append(rendition)
                break
    portrait = [item for item in candidates if item.get("height", 0) >= item.get("width", 0)]
    chosen = (portrait or candidates or [None])[0]
    return chosen.get("url") if chosen else None


async def search_stock_clip(client: httpx.AsyncClient, keyword: str) -> str | None:
    """Busca en Pexels si hay PEXELS_API_KEY; si no, en Pixabay."""
    if get_settings().PEXELS_API_KEY:
        return await search_pexels_clip(client, keyword)
    return await search_pixabay_clip(client, keyword)


async def download_clips(places: list[Place], workdir: Path) -> int:
    """Descarga un clip por lugar como 0.mp4, 1.mp4, ... sin huecos. Devuelve cuántos bajó."""
    clip_index = 0
    async with httpx.AsyncClient(timeout=60, follow_redirects=True) as client:
        for place in places:
            for keyword in [*place.keywords_pexels, FALLBACK_PEXELS_KEYWORD]:
                try:
                    url = await search_stock_clip(client, keyword)
                    if url is None:
                        continue
                    response = await client.get(url)
                    response.raise_for_status()
                except httpx.HTTPError as error:
                    logger.error(f"Falló la búsqueda o descarga del clip para {keyword!r}: {error}")
                    continue
                (workdir / f"{clip_index}.mp4").write_bytes(response.content)
                clip_index += 1
                break
            else:
                logger.warning(f"Sin clip para {place.name}; se omite")
    if clip_index == 0:
        raise ExternalServiceError("No se obtuvo ningún clip de stock (Pexels/Pixabay)")
    return clip_index


TTS_ATTEMPTS = 3  # Edge TTS responde a veces "NoAudioReceived" sin que cambie nada


def get_tts_voice(language: Language) -> str:
    settings = get_settings()
    return settings.TTS_VOICE_EN if language == "en" else settings.TTS_VOICE_ES


async def generate_narration_audio(narration: str, workdir: Path, language: Language) -> Path:
    audio_path = workdir / "narration.mp3"
    last_error = ""
    for attempt in range(1, TTS_ATTEMPTS + 1):
        result = await run_command(
            "edge-tts",
            "--voice",
            get_tts_voice(language),
            "--text",
            narration,
            "--write-media",
            str(audio_path),
            timeout_seconds=120,
        )
        if result.is_success and audio_path.is_file() and audio_path.stat().st_size >= 10_000:
            return audio_path
        last_error = result.stderr.strip()[-300:]
        logger.warning(f"Edge TTS falló (intento {attempt}/{TTS_ATTEMPTS}): {last_error}")
        if attempt < TTS_ATTEMPTS:
            await asyncio.sleep(2 * attempt)
    raise VideoGenerationError(
        f"Edge TTS no generó audio ({len(narration)} caracteres): {last_error}"
    )


async def measure_audio_duration(audio_path: Path) -> float:
    """Duración exacta del audio en segundos, medida con ffprobe."""
    result = await run_command(
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
        timeout_seconds=30,
    )
    try:
        duration = float(result.stdout.strip()) if result.is_success else 0.0
    except ValueError:
        duration = 0.0
    if duration <= 0:
        raise VideoGenerationError(
            f"ffprobe no pudo medir {audio_path.name}: {result.stderr.strip()[:200]}"
        )
    return duration


async def generate_captions(audio_path: Path, workdir: Path, language: Language) -> bool:
    """Genera narration.srt con Whisper (máx. 5 palabras por caption).

    Si falla, se sigue sin captions.
    """
    result = await run_command(
        "whisper",
        str(audio_path),
        "--model",
        get_settings().WHISPER_MODEL,
        "--language",
        language,
        "--output_format",
        "srt",
        "--word_timestamps",
        "True",
        "--max_words_per_line",
        "5",
        "--output_dir",
        str(workdir),
        timeout_seconds=300,
    )
    has_captions = result.is_success and (workdir / "narration.srt").is_file()
    if not has_captions:
        logger.warning(f"Whisper falló, video sin captions: {result.stderr.strip()[:300]}")
    return has_captions


async def run_compose(workdir: Path, duration: float, output: Path, crf: int | None = None) -> None:
    extra_env = {"CRF": str(crf)} if crf is not None else None
    result = await run_command(
        "bash",
        str(get_settings().COMPOSE_SCRIPT),
        str(workdir),
        str(duration),
        str(output),
        extra_env=extra_env,
        timeout_seconds=300,
    )
    if not result.is_success or not output.is_file():
        last_lines = "\n".join(result.stderr.strip().splitlines()[-5:])
        raise VideoGenerationError(f"compose.sh falló: {last_lines}")


async def compose_video(
    request_id: str, places: list[Place], narration: str, language: Language = "es"
) -> ComposedVideo:
    """Genera el MP4 en el workdir de la petición. No lo sube.

    El video dura lo que el audio de la narración + AUDIO_TAIL_SECONDS, para no cortarla.
    """
    workdir = get_workdir(request_id)
    workdir.mkdir(parents=True, exist_ok=True)

    clips_used = await download_clips(places, workdir)
    audio_path = await generate_narration_audio(narration, workdir, language)
    audio_duration = await measure_audio_duration(audio_path)
    duration = round(audio_duration + AUDIO_TAIL_SECONDS, 2)
    has_captions = await generate_captions(audio_path, workdir, language)

    output = workdir / OUTPUT_NAME
    await run_compose(workdir, duration, output)
    if output.stat().st_size > MAX_VIDEO_BYTES:
        logger.info(f"Video de {request_id} pasa de 16MB; se re-codifica con CRF={REENCODE_CRF}")
        await run_compose(workdir, duration, output, crf=REENCODE_CRF)

    logger.info(f"Video de {request_id}: audio {audio_duration:.2f}s, video {duration}s")
    return ComposedVideo(
        path=output, clips_used=clips_used, has_captions=has_captions, duration=duration
    )


async def upload_video(video_path: Path, filename: str) -> str:
    """Sube el MP4 a R2 con el aws cli y devuelve la URL pública."""
    settings = get_settings()
    key = f"videos/{filename}"
    result = await run_command(
        "aws",
        "s3",
        "cp",
        str(video_path),
        f"s3://{settings.R2_BUCKET}/{key}",
        "--endpoint-url",
        f"https://{settings.R2_ACCOUNT_ID}.r2.cloudflarestorage.com",
        "--region",
        "auto",
        "--content-type",
        "video/mp4",
        extra_env={
            "AWS_ACCESS_KEY_ID": settings.R2_ACCESS_KEY_ID,
            "AWS_SECRET_ACCESS_KEY": settings.R2_SECRET_ACCESS_KEY,
        },
        timeout_seconds=120,
    )
    if not result.is_success:
        raise ExternalServiceError(f"Falló la subida a R2: {result.stderr.strip()[-300:]}")
    # R2_PUBLIC_BUCKET puede ser un dominio ("videos.example.com") o una URL completa.
    public_base = settings.R2_PUBLIC_BUCKET.strip().rstrip("/")
    if not public_base.startswith(("http://", "https://")):
        public_base = f"https://{public_base}"
    return f"{public_base}/{key}"
