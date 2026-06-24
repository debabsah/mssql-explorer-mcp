# Copyright 2026 Debabrata Saha
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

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
