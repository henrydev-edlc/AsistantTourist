"""compose.sh + QC con FFmpeg real y medios sintéticos (sin Pexels, TTS ni R2).

Correr con: pytest -m integration
"""

import shutil

import pytest

from src.services import qc_service, video_service
from src.utils.process import run_command

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not all(shutil.which(tool) for tool in ["ffmpeg", "ffprobe", "bc"]),
        reason="requiere ffmpeg, ffprobe y bc",
    ),
]

AUDIO_SECONDS = 15


async def ffmpeg(*args: str) -> None:
    result = await run_command("ffmpeg", "-y", "-loglevel", "error", *args, timeout_seconds=120)
    assert result.is_success, result.stderr


async def test_video_compose_produces_video_that_passes_format_checks(tmp_path):
    # Arrange: 2 clips cortos y horizontales (compose.sh debe escalar y repetir) + audio.
    for index in range(2):
        await ffmpeg(
            "-f",
            "lavfi",
            "-i",
            f"testsrc2=size=640x360:rate=30:duration={3 + index}",
            str(tmp_path / f"{index}.mp4"),
        )
    await ffmpeg(
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:duration={AUDIO_SECONDS}",
        str(tmp_path / "narration.mp3"),
    )
    output = tmp_path / "output.mp4"

    # Act
    audio_duration = await video_service.measure_audio_duration(tmp_path / "narration.mp3")
    duration = audio_duration + 1
    await video_service.run_compose(tmp_path, duration, output)
    result = await qc_service.check_video(output, duration)

    # Assert: el tamaño depende del contenido sintético, así que no se revisa aquí.
    format_problems = [problem for problem in result.problems if "Tamaño" not in problem]
    assert format_problems == [], result.reason
    assert abs(result.duration - duration) < 0.2
