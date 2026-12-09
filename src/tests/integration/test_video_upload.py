"""upload_video: arma la URL pública con R2_PUBLIC_BUCKET como dominio o como URL.

Es de integración porque video_service solo lleva tests de integración (rules/testing.md).
El aws cli se simula: no se sube nada a R2. Correr con: pytest -m integration
"""

from pathlib import Path

import pytest

from src.config import get_settings
from src.services import video_service
from src.utils.process import CommandResult

pytestmark = pytest.mark.integration


@pytest.mark.parametrize(
    ("public_bucket", "expected"),
    [
        ("videos.example.com", "https://videos.example.com/videos/a.mp4"),
        ("https://pub-123.r2.dev", "https://pub-123.r2.dev/videos/a.mp4"),
        ("https://pub-123.r2.dev/", "https://pub-123.r2.dev/videos/a.mp4"),
    ],
)
async def test_upload_video_builds_public_url(monkeypatch, public_bucket, expected):
    async def fake_run_command(*args, **kwargs):
        return CommandResult(return_code=0, stdout="", stderr="")

    monkeypatch.setattr(video_service, "run_command", fake_run_command)
    monkeypatch.setattr(get_settings(), "R2_PUBLIC_BUCKET", public_bucket)

    assert await video_service.upload_video(Path("a.mp4"), "a.mp4") == expected
