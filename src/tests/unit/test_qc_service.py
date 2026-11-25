import json
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from src.services import qc_service
from src.utils.process import CommandResult

MB = 1024 * 1024


def make_file(tmp_path: Path, size_bytes: int) -> Path:
    path = tmp_path / "output.mp4"
    with path.open("wb") as file:
        file.truncate(size_bytes)
    return path


def ffprobe_output(duration="25.0", width=1080, height=1920, has_audio=True) -> CommandResult:
    streams = [{"codec_type": "video", "width": width, "height": height}]
    if has_audio:
        streams.append({"codec_type": "audio"})
    info = {"streams": streams, "format": {"duration": duration} if duration else {}}
    return CommandResult(0, json.dumps(info), "")


@pytest.fixture
def ffprobe(monkeypatch) -> AsyncMock:
    mock = AsyncMock(return_value=ffprobe_output())
    monkeypatch.setattr(qc_service, "run_command", mock)
    return mock


async def test_qc_valid_video_passes(tmp_path, ffprobe):
    result = await qc_service.check_video(make_file(tmp_path, 5 * MB), 25)
    assert (result.is_pass, result.reason, result.has_audio) == (True, None, True)


async def test_qc_missing_file_fails(tmp_path, ffprobe):
    result = await qc_service.check_video(tmp_path / "no-existe.mp4", 25)
    assert not result.is_pass
    ffprobe.assert_not_called()


@pytest.mark.parametrize(
    ("size_bytes", "problem"),
    [(MB // 2, "< 1MB"), (17 * MB, "> 16MB")],
    ids=["chico", "grande"],
)
async def test_qc_bad_size_fails(tmp_path, ffprobe, size_bytes, problem):
    result = await qc_service.check_video(make_file(tmp_path, size_bytes), 25)
    assert not result.is_pass and problem in result.reason


@pytest.mark.parametrize(
    ("probe", "problem"),
    [
        (ffprobe_output(duration="30.0"), "Duración"),
        (ffprobe_output(duration=None), "Sin duración"),
        (ffprobe_output(has_audio=False), "Sin audio"),
        (ffprobe_output(width=1920, height=1080), "Resolución"),
        (CommandResult(1, "", "Invalid data"), "ffprobe falló"),
    ],
    ids=["duracion_fuera", "sin_duracion", "sin_audio", "horizontal", "ffprobe_falla"],
)
async def test_qc_bad_video_fails(tmp_path, ffprobe, probe, problem):
    ffprobe.return_value = probe
    result = await qc_service.check_video(make_file(tmp_path, 5 * MB), 25)
    assert not result.is_pass and problem in result.reason


async def test_qc_duration_within_tolerance_passes(tmp_path, ffprobe):
    ffprobe.return_value = ffprobe_output(duration="27.9")
    result = await qc_service.check_video(make_file(tmp_path, 5 * MB), 25)
    assert result.is_pass
