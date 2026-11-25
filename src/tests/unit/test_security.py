import pytest

from src.core.exceptions import InvalidSignatureError, InvalidVerifyTokenError
from src.core.security import verify_subscription, verify_webhook_signature
from src.tests.conftest import sign

SECRET = "test-app-secret"
BODY = b'{"object":"whatsapp_business_account"}'


def test_security_valid_signature_passes():
    verify_webhook_signature(BODY, sign(BODY), SECRET)


@pytest.mark.parametrize(
    "header",
    [None, "", "md5=abc", "sha256=deadbeef", sign(b"otro body")],
    ids=["ausente", "vacia", "prefijo", "hex_incorrecto", "otro_body"],
)
def test_security_invalid_signature_raises(header):
    with pytest.raises(InvalidSignatureError):
        verify_webhook_signature(BODY, header, SECRET)


def test_security_signature_with_other_secret_raises():
    with pytest.raises(InvalidSignatureError):
        verify_webhook_signature(BODY, sign(BODY, secret="otro"), SECRET)


def test_security_subscription_valid_passes():
    verify_subscription("subscribe", "token", "token")


@pytest.mark.parametrize(
    ("mode", "token"),
    [("subscribe", "malo"), ("unsubscribe", "token"), (None, "token"), ("subscribe", None)],
)
def test_security_subscription_invalid_raises(mode, token):
    with pytest.raises(InvalidVerifyTokenError):
        verify_subscription(mode, token, "token")
