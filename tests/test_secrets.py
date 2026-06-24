import keyring
import pytest

from mssql_explorer_mcp.secrets import KeyringSecretProvider


def test_returns_password_from_keyring(monkeypatch):
    seen = {}

    def fake_get(service, login):
        seen["service"] = service
        seen["login"] = login
        return "s3cret"

    monkeypatch.setattr(keyring, "get_password", fake_get)

    provider = KeyringSecretProvider()
    assert provider.get_password("svc_reporting") == "s3cret"
    assert seen["login"] == "svc_reporting"
    assert seen["service"] == KeyringSecretProvider.SERVICE


def test_missing_password_raises_lookup_error(monkeypatch):
    monkeypatch.setattr(keyring, "get_password", lambda service, login: None)

    with pytest.raises(LookupError):
        KeyringSecretProvider().get_password("nobody")
