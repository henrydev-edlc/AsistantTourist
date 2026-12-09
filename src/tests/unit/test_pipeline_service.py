import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.core.exceptions import ExternalServiceError
from src.models.message import MessageStatus
from src.schemas.agents import Intent, Place, Places, Route, Script
from src.services import (
    intent_service,
    location_matcher_service,
    message_service,
    pipeline_service,
    qc_service,
    route_service,
    script_service,
    video_service,
    whatsapp_service,
)
from src.services.qc_service import QCResult
from src.services.video_service import ComposedVideo

MESSAGE_ID = uuid.uuid4()
PLACE = Place(name="Agua Azul", description="Cascadas", category="natural", keywords_pexels=["x"])


@pytest.fixture
def mocks(monkeypatch) -> SimpleNamespace:
    """Todos los pasos simulados con el camino feliz; cada test cambia lo que necesita."""
    session = MagicMock(rollback=AsyncMock())

    @asynccontextmanager
    async def fake_session_maker():
        yield session

    message = SimpleNamespace(id=MESSAGE_ID, text="Chiapas", phone="52155")
    found = SimpleNamespace(
        session=session,
        get_message=AsyncMock(return_value=message),
        update_status=AsyncMock(),
        parse_intent=AsyncMock(
            return_value=Intent(is_tourism=True, location="Chiapas", count=1, duration=25)
        ),
        match_places=AsyncMock(return_value=Places(location="Chiapas", places=[PLACE])),
        write_script=AsyncMock(return_value=Script(narration="Bienvenidos a Chiapas")),
        compose_video=AsyncMock(
            return_value=ComposedVideo(
                path=Path("/tmp/x.mp4"), clips_used=1, has_captions=True, duration=36.2
            )
        ),
        check_video=AsyncMock(return_value=QCResult(is_pass=True)),
        upload_video=AsyncMock(return_value="https://cdn/videos/x.mp4"),
        send_video=AsyncMock(),
        send_text=AsyncMock(),
        plan_route=AsyncMock(
            return_value=Route(
                origin="Tuxtla Gutiérrez, Chiapas, México",
                destination="Palenque, Chiapas, México",
                transport_mode="transit",
            )
        ),
        cleanup_workdir=MagicMock(),
    )
    monkeypatch.setattr(pipeline_service, "async_session_maker", fake_session_maker)
    for module, names in [
        (message_service, ["get_message", "update_status"]),
        (intent_service, ["parse_intent"]),
        (location_matcher_service, ["match_places"]),
        (script_service, ["write_script"]),
        (video_service, ["compose_video", "upload_video", "cleanup_workdir"]),
        (qc_service, ["check_video"]),
        (whatsapp_service, ["send_video", "send_text"]),
        (route_service, ["plan_route"]),
    ]:
        for name in names:
            monkeypatch.setattr(module, name, getattr(found, name))
    return found


def final_status(mocks) -> tuple:
    call = mocks.update_status.call_args
    return call.args[2], call.kwargs


async def test_pipeline_happy_path_sends_video(mocks):
    await pipeline_service.run(MESSAGE_ID)
    mocks.send_video.assert_awaited_once_with("52155", "https://cdn/videos/x.mp4")
    status, fields = final_status(mocks)
    assert status == MessageStatus.SENT and fields["video_url"] == "https://cdn/videos/x.mp4"


async def test_pipeline_marks_processing_first(mocks):
    await pipeline_service.run(MESSAGE_ID)
    assert mocks.update_status.call_args_list[0].args[2] == MessageStatus.PROCESSING


async def test_pipeline_uploads_with_message_id_filename(mocks):
    await pipeline_service.run(MESSAGE_ID)
    assert mocks.upload_video.call_args.args[1] == f"{MESSAGE_ID}.mp4"


@pytest.mark.parametrize("language", ["es", "en"])
@pytest.mark.parametrize("kind", ["greeting", "farewell", "other"])
async def test_pipeline_not_tourism_replies_by_kind_and_language(mocks, kind, language):
    mocks.parse_intent.return_value = Intent(
        is_tourism=False, reason="x", kind=kind, language=language
    )
    await pipeline_service.run(MESSAGE_ID)
    expected = pipeline_service.NOT_TOURISM_REPLIES[kind][language]
    mocks.send_text.assert_awaited_once_with("52155", expected)
    assert final_status(mocks)[0] == MessageStatus.NOT_TOURISM
    mocks.match_places.assert_not_called()


def test_pipeline_not_tourism_replies_are_distinct():
    replies = pipeline_service.NOT_TOURISM_REPLIES
    assert len({replies[kind]["es"] for kind in replies}) == 3
    assert len({replies[kind]["en"] for kind in replies}) == 3


async def test_pipeline_not_tourism_without_kind_gets_help_text(mocks):
    mocks.parse_intent.return_value = Intent(is_tourism=False, reason="saludo")
    await pipeline_service.run(MESSAGE_ID)
    mocks.send_text.assert_awaited_once_with(
        "52155", pipeline_service.NOT_TOURISM_REPLIES["other"]["es"]
    )


async def test_pipeline_no_places_replies_with_text(mocks):
    mocks.match_places.return_value = Places(location="Comitán", places=[], warning="sin datos")
    await pipeline_service.run(MESSAGE_ID)
    mocks.send_text.assert_awaited_once_with("52155", pipeline_service.NO_PLACES_REPLY["es"])
    status, fields = final_status(mocks)
    assert status == MessageStatus.FAILED and fields["error"] == "sin lugares"
    mocks.write_script.assert_not_called()
    mocks.send_video.assert_not_called()


async def test_pipeline_no_places_replies_in_english(mocks):
    mocks.parse_intent.return_value = Intent(
        is_tourism=True, location="Comitán", count=1, duration=35, language="en"
    )
    mocks.match_places.return_value = Places(location="Comitán", places=[])
    await pipeline_service.run(MESSAGE_ID)
    mocks.send_text.assert_awaited_once_with("52155", pipeline_service.NO_PLACES_REPLY["en"])


async def test_pipeline_passes_language_to_script_and_video(mocks):
    mocks.parse_intent.return_value = Intent(
        is_tourism=True, location="Oaxaca", count=1, duration=35, language="en"
    )
    await pipeline_service.run(MESSAGE_ID)
    assert mocks.write_script.call_args.args[3] == "en"
    assert mocks.compose_video.call_args.args[3] == "en"


async def test_pipeline_qc_uses_measured_video_duration(mocks):
    await pipeline_service.run(MESSAGE_ID)
    assert mocks.check_video.call_args.args[1] == 36.2


def route_intent(language: str = "es") -> Intent:
    return Intent(is_tourism=True, location="Palenque", intent="route", language=language)


async def test_pipeline_route_sends_maps_link_without_video(mocks):
    mocks.parse_intent.return_value = route_intent()
    await pipeline_service.run(MESSAGE_ID)
    mocks.plan_route.assert_awaited_once_with("Chiapas", "es")
    text = mocks.send_text.call_args.args[1]
    assert "google.com/maps/dir/" in text and "travelmode=transit" in text
    status, fields = final_status(mocks)
    assert status == MessageStatus.SENT and fields["location"] == "Palenque, Chiapas, México"
    for step in [mocks.match_places, mocks.write_script, mocks.compose_video, mocks.send_video]:
        step.assert_not_called()


async def test_pipeline_route_without_destination_asks_again(mocks):
    mocks.parse_intent.return_value = route_intent("en")
    mocks.plan_route.return_value = Route()
    await pipeline_service.run(MESSAGE_ID)
    mocks.send_text.assert_awaited_once_with("52155", route_service.NO_ROUTE_REPLY["en"])
    status, fields = final_status(mocks)
    assert status == MessageStatus.FAILED and fields["error"] == "ruta sin destino"


async def test_pipeline_video_intent_does_not_plan_route(mocks):
    await pipeline_service.run(MESSAGE_ID)
    mocks.plan_route.assert_not_called()


async def test_pipeline_qc_failure_sends_error_text_not_video(mocks):
    mocks.check_video.return_value = QCResult(is_pass=False, problems=["Sin audio"])
    await pipeline_service.run(MESSAGE_ID)
    status, fields = final_status(mocks)
    assert status == MessageStatus.QC_FAILED and fields["error"] == "Sin audio"
    mocks.send_text.assert_awaited_once_with("52155", pipeline_service.ERROR_REPLY["es"])
    mocks.upload_video.assert_not_called()
    mocks.send_video.assert_not_called()


async def test_pipeline_error_replies_in_user_language(mocks):
    mocks.parse_intent.return_value = Intent(
        is_tourism=True, location="Oaxaca", count=1, duration=35, language="en"
    )
    mocks.compose_video.side_effect = RuntimeError("boom")
    await pipeline_service.run(MESSAGE_ID)
    mocks.send_text.assert_awaited_once_with("52155", pipeline_service.ERROR_REPLY["en"])


async def test_pipeline_intent_error_replies_in_spanish(mocks):
    mocks.parse_intent.side_effect = ExternalServiceError("Gemini caído")
    await pipeline_service.run(MESSAGE_ID)
    mocks.send_text.assert_awaited_once_with("52155", pipeline_service.ERROR_REPLY["es"])


async def test_pipeline_route_error_replies_with_error_text(mocks):
    mocks.parse_intent.return_value = route_intent()
    mocks.plan_route.side_effect = ExternalServiceError("Gemini caído")
    await pipeline_service.run(MESSAGE_ID)
    mocks.send_text.assert_awaited_once_with("52155", pipeline_service.ERROR_REPLY["es"])


async def test_pipeline_error_after_video_sent_does_not_send_error_text(mocks):
    async def fail_on_sent(db, message, status, **fields):
        if status == MessageStatus.SENT:
            raise RuntimeError("DB caída")

    mocks.update_status.side_effect = fail_on_sent
    await pipeline_service.run(MESSAGE_ID)
    mocks.send_video.assert_awaited_once()
    mocks.send_text.assert_not_called()


async def test_pipeline_error_notification_failure_does_not_raise(mocks):
    mocks.compose_video.side_effect = RuntimeError("boom")
    mocks.send_text.side_effect = ExternalServiceError("WhatsApp caído")
    await pipeline_service.run(MESSAGE_ID)
    assert final_status(mocks)[0] == MessageStatus.FAILED


async def test_pipeline_app_error_marks_failed(mocks):
    mocks.match_places.side_effect = ExternalServiceError("Gemini caído")
    await pipeline_service.run(MESSAGE_ID)
    status, fields = final_status(mocks)
    assert status == MessageStatus.FAILED and fields["error"] == "Gemini caído"
    mocks.session.rollback.assert_awaited_once()


async def test_pipeline_unexpected_error_marks_failed(mocks):
    mocks.compose_video.side_effect = RuntimeError("boom")
    await pipeline_service.run(MESSAGE_ID)
    status, fields = final_status(mocks)
    assert status == MessageStatus.FAILED and "boom" in fields["error"]


@pytest.mark.parametrize("step", ["parse_intent", "upload_video", None])
async def test_pipeline_always_cleans_workdir(mocks, step):
    if step:
        getattr(mocks, step).side_effect = RuntimeError("falla")
    await pipeline_service.run(MESSAGE_ID)
    mocks.cleanup_workdir.assert_called_once_with(str(MESSAGE_ID))
