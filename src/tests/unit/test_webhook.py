import json
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from src.services import message_service, pipeline_service
from src.tests.conftest import sign


def whatsapp_payload(*messages: dict) -> dict:
    return {
        "object": "whatsapp_business_account",
        "entry": [{"changes": [{"field": "messages", "value": {"messages": list(messages)}}]}],
    }


def text_message(wamid: str = "wamid.1", body: str = "Chiapas") -> dict:
    return {"id": wamid, "from": "5215512345678", "type": "text", "text": {"body": body}}


@pytest.fixture
def register(monkeypatch) -> AsyncMock:
    mock = AsyncMock(side_effect=lambda db, wamid, phone, text: SimpleNamespace(id=uuid.uuid4()))
    monkeypatch.setattr(message_service, "register_message", mock)
    return mock


@pytest.fixture
def run_pipeline(monkeypatch) -> AsyncMock:
    mock = AsyncMock()
    monkeypatch.setattr(pipeline_service, "run", mock)
    return mock


async def post_signed(client, payload, signature: str | None = None):
    body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    headers = {"content-type": "application/json"}
    headers["x-hub-signature-256"] = signature if signature is not None else sign(body)
    return await client.post("/webhook", content=body, headers=headers)


async def test_webhook_verify_valid_token_returns_challenge(client):
    response = await client.get(
        "/webhook",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "test-verify-token",
            "hub.challenge": "42",
        },
    )
    assert (response.status_code, response.text) == (200, "42")


async def test_webhook_verify_invalid_token_returns_403(client):
    response = await client.get(
        "/webhook",
        params={"hub.mode": "subscribe", "hub.verify_token": "malo", "hub.challenge": "42"},
    )
    assert response.status_code == 403


async def test_webhook_missing_signature_returns_401(client, register, run_pipeline):
    response = await client.post("/webhook", json=whatsapp_payload(text_message()))
    assert response.status_code == 401
    register.assert_not_called()


async def test_webhook_invalid_signature_returns_401(client, register, run_pipeline):
    response = await post_signed(client, whatsapp_payload(text_message()), "sha256=abc")
    assert response.status_code == 401
    register.assert_not_called()


async def test_webhook_text_message_starts_pipeline(client, register, run_pipeline):
    response = await post_signed(client, whatsapp_payload(text_message()))
    assert response.json() == {"status": "ok", "accepted": 1}
    run_pipeline.assert_awaited_once()


async def test_webhook_text_message_is_registered(client, register, run_pipeline):
    await post_signed(client, whatsapp_payload(text_message("wamid.X", "Oaxaca")))
    register.assert_awaited_once_with(None, wamid="wamid.X", phone="5215512345678", text="Oaxaca")


async def test_webhook_duplicate_wamid_is_not_processed(client, register, run_pipeline):
    register.side_effect = None
    register.return_value = None
    response = await post_signed(client, whatsapp_payload(text_message()))
    assert response.json() == {"status": "ok", "accepted": 0}
    run_pipeline.assert_not_called()


async def test_webhook_several_messages_are_accepted(client, register, run_pipeline):
    payload = whatsapp_payload(text_message("wamid.1"), text_message("wamid.2"))
    response = await post_signed(client, payload)
    assert response.json()["accepted"] == 2


@pytest.mark.parametrize(
    "payload",
    [
        whatsapp_payload({"id": "wamid.img", "from": "52155", "type": "image"}),
        {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "field": "messages",
                            "value": {"statuses": [{"id": "wamid.1", "status": "read"}]},
                        }
                    ]
                }
            ],
        },
    ],
    ids=["imagen", "estado_de_entrega"],
)
async def test_webhook_non_text_payload_accepts_nothing(client, register, run_pipeline, payload):
    response = await post_signed(client, payload)
    assert response.json() == {"status": "ok", "accepted": 0}
    register.assert_not_called()


@pytest.mark.parametrize("body", [b"no es json", b'{"entry": []}'], ids=["no_json", "sin_object"])
async def test_webhook_invalid_payload_returns_ignored(client, register, run_pipeline, body):
    response = await post_signed(client, body)
    assert (response.status_code, response.json()) == (200, {"status": "ignored", "accepted": 0})
