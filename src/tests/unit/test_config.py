import pytest
from pydantic import ValidationError

from src.config import Settings


@pytest.fixture
def no_stock_keys(monkeypatch) -> None:
    monkeypatch.delenv("PEXELS_API_KEY", raising=False)
    monkeypatch.delenv("PIXABAY_API_KEY", raising=False)


def test_config_without_stock_keys_raises(no_stock_keys):
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


@pytest.mark.parametrize(
    "env_name",
    ["PEXELS_API_KEY", "PIXABAY_API_KEY"],
    ids=["solo_pexels", "solo_pixabay"],
)
def test_config_with_one_stock_key_is_valid(no_stock_keys, monkeypatch, env_name):
    monkeypatch.setenv(env_name, "test-key")
    settings = Settings(_env_file=None)
    assert getattr(settings, env_name) == "test-key"
