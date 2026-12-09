"""video_service: duración medida con ffprobe (real), límites 35-45 s y elección de clips.

Correr con: pytest -m integration
"""

import shutil

import pytest

from src.core.exceptions import VideoGenerationError
from src.services import video_service
from src.utils.process import run_command

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not all(shutil.which(tool) for tool in ["ffmpeg", "ffprobe"]),
        reason="requiere ffmpeg y ffprobe",
    ),
]


async def make_audio(path, seconds: float) -> None:
    result = await run_command(
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:duration={seconds}",
        str(path),
        timeout_seconds=60,
    )
    assert result.is_success, result.stderr


async def test_video_measure_audio_duration_matches_real_audio(tmp_path):
    # Arrange
    audio_path = tmp_path / "narration.mp3"
    await make_audio(audio_path, 38.5)

    # Act
    duration = await video_service.measure_audio_duration(audio_path)

    # Assert: el MP3 agrega unos ms de relleno
    assert duration == pytest.approx(38.5, abs=0.1)


async def test_video_measure_audio_duration_invalid_file_raises(tmp_path):
    not_audio = tmp_path / "narration.mp3"
    not_audio.write_text("esto no es audio")
    with pytest.raises(VideoGenerationError):
        await video_service.measure_audio_duration(not_audio)


@pytest.mark.parametrize(
    ("language", "voice"),
    [("es", "es-MX-DaliaNeural"), ("en", "en-US-ChristopherNeural")],
)
def test_video_tts_voice_depends_on_language(language, voice):
    assert video_service.get_tts_voice(language) == voice


@pytest.mark.parametrize(
    ("audio_seconds", "expected"),
    [(20.0, 35.0), (34.0, 35.0), (38.5, 39.5), (44.0, 45.0)],
    ids=["corto_usa_minimo", "justo_bajo_minimo", "normal", "maximo"],
)
def test_video_duration_is_audio_plus_tail_with_35s_minimum(audio_seconds, expected):
    assert video_service.get_video_duration(audio_seconds) == expected


@pytest.mark.parametrize(
    ("audio_seconds", "expected"),
    [(40.0, 0), (44.0, 0), (46.7, 9), (60.0, 15)],
    ids=["cabe", "limite", "se_pasa", "tope_15"],
)
def test_video_speedup_fits_audio_in_44s(audio_seconds, expected):
    assert video_service.get_speedup_percent(audio_seconds) == expected


def test_video_choose_rendition_prefers_smallest_full_hd():
    files = [
        {"width": 2160, "height": 3840, "link": "4k"},
        {"width": 1440, "height": 2560, "link": "2k"},
        {"width": 1080, "height": 1920, "link": "hd"},
        {"width": 720, "height": 1280, "link": "sd"},
    ]
    assert video_service.choose_rendition(files)["link"] == "hd"


def test_video_choose_rendition_without_full_hd_takes_largest():
    files = [
        {"width": 540, "height": 960, "link": "a"},
        {"width": 720, "height": 1280, "link": "b"},
    ]
    assert video_service.choose_rendition(files)["link"] == "b"
