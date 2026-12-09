"""Paso 5: verifica el MP4 con ffprobe antes de subirlo y enviarlo."""

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

from src.config import (
    DURATION_TOLERANCE_SECONDS,
    MAX_VIDEO_BYTES,
    MIN_VIDEO_BYTES,
    VIDEO_HEIGHT,
    VIDEO_WIDTH,
)
from src.utils.process import run_command

logger = logging.getLogger(__name__)


@dataclass
class QCResult:
    is_pass: bool
    duration: float | None = None
    has_audio: bool = False
    file_size_mb: float | None = None
    problems: list[str] = field(default_factory=list)

    @property
    def reason(self) -> str | None:
        return "; ".join(self.problems) or None


async def check_video(video_path: Path, expected_duration: float) -> QCResult:
    if not video_path.is_file():
        return QCResult(is_pass=False, problems=[f"No existe {video_path}"])

    size_bytes = video_path.stat().st_size
    result = QCResult(is_pass=False, file_size_mb=round(size_bytes / 1024 / 1024, 2))

    if size_bytes < MIN_VIDEO_BYTES:
        result.problems.append(f"Tamaño {result.file_size_mb}MB < 1MB (probablemente corrupto)")
    if size_bytes > MAX_VIDEO_BYTES:
        result.problems.append(f"Tamaño {result.file_size_mb}MB > 16MB (WhatsApp no lo acepta)")

    probe = await run_command(
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration:stream=codec_type,width,height",
        "-of",
        "json",
        str(video_path),
        timeout_seconds=30,
    )
    if not probe.is_success:
        result.problems.append(f"ffprobe falló: {probe.stderr.strip()[:200]}")
        return result

    info = json.loads(probe.stdout or "{}")
    streams = info.get("streams", [])
    duration_text = info.get("format", {}).get("duration")
    result.duration = round(float(duration_text), 1) if duration_text else None
    result.has_audio = any(stream.get("codec_type") == "audio" for stream in streams)
    video_stream = next((stream for stream in streams if stream.get("codec_type") == "video"), {})

    if result.duration is None:
        result.problems.append("Sin duración")
    elif abs(result.duration - expected_duration) > DURATION_TOLERANCE_SECONDS:
        result.problems.append(f"Duración {result.duration}s (esperado {expected_duration}s ±3s)")
    if not result.has_audio:
        result.problems.append("Sin audio")
    resolution = (video_stream.get("width"), video_stream.get("height"))
    if resolution != (VIDEO_WIDTH, VIDEO_HEIGHT):
        result.problems.append(f"Resolución {resolution[0]}x{resolution[1]} (esperado 1080x1920)")

    result.is_pass = not result.problems
    if not result.is_pass:
        logger.warning(f"QC falló para {video_path}: {result.reason}")
    return result
