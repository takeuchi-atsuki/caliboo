import pytest

from caliboo_api.config import get_settings


def test_get_settings_default_url(monkeypatch):
    monkeypatch.delenv("CALIBOO_DATABASE_URL", raising=False)
    url = get_settings().database_url
    assert url.drivername == "postgresql+psycopg"
    assert (url.host, url.port, url.database) == ("127.0.0.1", 55432, "caliboo")


def test_get_settings_env_override(monkeypatch):
    monkeypatch.setenv("CALIBOO_DATABASE_URL", "postgresql://app@db:5432/shared")
    url = get_settings().database_url
    assert url.drivername == "postgresql+psycopg"
    assert (url.username, url.host, url.database) == ("app", "db", "shared")


def test_get_settings_cookie_secure_default_false(monkeypatch):
    monkeypatch.delenv("CALIBOO_COOKIE_SECURE", raising=False)

    settings = get_settings()

    assert settings.cookie_secure is False


@pytest.mark.parametrize("value", ["1", "true", "True", "TRUE"])
def test_get_settings_cookie_secure_enabled_values(monkeypatch, value):
    monkeypatch.setenv("CALIBOO_COOKIE_SECURE", value)

    assert get_settings().cookie_secure is True


@pytest.mark.parametrize("value", ["0", "false", "", "no"])
def test_get_settings_cookie_secure_disabled_values(monkeypatch, value):
    monkeypatch.setenv("CALIBOO_COOKIE_SECURE", value)

    assert get_settings().cookie_secure is False
