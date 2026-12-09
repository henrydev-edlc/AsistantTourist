"""video_service: voz y captions según el idioma, y duración medida del audio."""

from pathlib import Path

import pytest

from src.core.exceptions import VideoGenerationError
from src.services import video_service
from src.utils.process import CommandResult


@pytest.fixture
def commands(monkeypatch) -> list[tuple]:
    """Registra los comandos y responde como ffprobe con 38.5 s."""
    calls: list[tuple] = []

    async def fake_run_command(*args, **kwargs):
        calls.append(args)
        return CommandResult(return_code=0, stdout="38.500000\n", stderr="")

    monkeypatch.setattr(video_service, "run_command", fake_run_command)
    return calls


async def test_measure_audio_duration_parses_ffprobe(commands):
    assert await video_service.measure_audio_duration(Path("a.mp3")) == 38.5
    assert commands[0][0] == "ffprobe"


@pytest.mark.parametrize(
    "result",
    [
        CommandResult(return_code=1, stdout="", stderr="No such file"),
        CommandResult(return_code=0, stdout="N/A", stderr=""),
    ],
    ids=["falla", "sin_numero"],
)
async def test_measure_audio_duration_error_raises(monkeypatch, result):
    async def fake_run_command(*args, **kwargs):
        return result

    monkeypatch.setattr(video_service, "run_command", fake_run_command)
    with pytest.raises(VideoGenerationError):
        await video_service.measure_audio_duration(Path("a.mp3"))


@pytest.mark.parametrize(
    ("language", "voice"),
    [("es", "es-MX-DaliaNeural"), ("en", "en-US-ChristopherNeural")],
)
def test_tts_voice_depends_on_language(language, voice):
    assert video_service.get_tts_voice(language) == voice


@pytest.mark.parametrize("language", ["es", "en"])
async def test_captions_use_language(commands, tmp_path, language):
    await video_service.generate_captions(tmp_path / "narration.mp3", tmp_path, language)
    args = commands[0]
    assert args[args.index("--language") + 1] == language
