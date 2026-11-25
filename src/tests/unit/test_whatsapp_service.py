import json

import httpx
import pytest

from src.core.exceptions import ExternalServiceError
from src.services import whatsapp_service


@pytest.fixture
def meta_api(monkeypatch):
    """Sustituye la API de Meta: `responses` se consume en orden y `requests` guarda lo enviado."""
    state = {"responses": [], "requests": []}

    def handler(request: httpx.Request) -> httpx.Response:
        state["requests"].append(request)
        response = state["responses"].pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    real_client = httpx.AsyncClient
    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(
        whatsapp_service.httpx,
        "AsyncClient",
        lambda **kwargs: real_client(transport=transport, **kwargs),
    )
    monkeypatch.setattr(whatsapp_service, "RATE_LIMIT_WAIT_SECONDS", 0)
    return state


def ok_response(wamid: str = "wamid.sent") -> httpx.Response:
    return httpx.Response(200, json={"messages": [{"id": wamid}]})


async def test_whatsapp_send_video_returns_wamid(meta_api):
    meta_api["responses"] = [ok_response()]
    assert await whatsapp_service.send_video("52155", "https://cdn/v.mp4") == "wamid.sent"


async def test_whatsapp_send_video_sends_link_payload(meta_api):
    meta_api["responses"] = [ok_response()]
    await whatsapp_service.send_video("52155", "https://cdn/v.mp4")
    request = meta_api["requests"][0]
    assert json.loads(request.content) == {
        "messaging_product": "whatsapp",
        "to": "52155",
        "type": "video",
        "video": {"link": "https://cdn/v.mp4"},
    }
    assert request.headers["authorization"] == "Bearer test-whatsapp-token"
    assert request.url.path == "/v21.0/1234567890/messages"


async def test_whatsapp_send_text_sends_body(meta_api):
    meta_api["responses"] = [ok_response()]
    await whatsapp_service.send_text("52155", "hola")
    assert json.loads(meta_api["requests"][0].content)["text"] == {"body": "hola"}


async def test_whatsapp_rate_limit_retries_once(meta_api):
    meta_api["responses"] = [httpx.Response(429, json={}), ok_response()]
    assert await whatsapp_service.send_text("52155", "hola") == "wamid.sent"
    assert len(meta_api["requests"]) == 2


async def test_whatsapp_rate_limit_twice_raises(meta_api):
    meta_api["responses"] = [httpx.Response(429, json={}), httpx.Response(429, json={})]
    with pytest.raises(ExternalServiceError):
        await whatsapp_service.send_text("52155", "hola")


async def test_whatsapp_error_response_raises_with_detail(meta_api):
    meta_api["responses"] = [httpx.Response(400, json={"error": {"message": "Invalid parameter"}})]
    with pytest.raises(ExternalServiceError, match="Invalid parameter"):
        await whatsapp_service.send_video("52155", "https://cdn/v.mp4")


async def test_whatsapp_connection_error_raises(meta_api):
    meta_api["responses"] = [httpx.ConnectError("sin red")]
    with pytest.raises(ExternalServiceError):
        await whatsapp_service.send_text("52155", "hola")


@pytest.mark.parametrize(
    ("phone", "expected"),
    [
        ("5215512345678", "525512345678"),
        ("525512345678", "525512345678"),
        ("14155550123", "14155550123"),
        ("5215512", "5215512"),
    ],
    ids=["mx_con_1", "mx_sin_1", "otro_pais", "mx_corto"],
)
def test_whatsapp_normalize_recipient_strips_mexico_mobile_1(phone, expected):
    assert whatsapp_service.normalize_recipient(phone) == expected


async def test_whatsapp_send_text_to_mexican_mobile_drops_1(meta_api):
    meta_api["responses"] = [ok_response()]
    await whatsapp_service.send_text("5215512345678", "hola")
    assert json.loads(meta_api["requests"][0].content)["to"] == "525512345678"
