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

"""Microsoft Entra ID (Azure AD) authentication mode."""

import pytest

from mssql_explorer_mcp.connection import build_connection_string, resolve_password
from mssql_explorer_mcp.identity import entra_identity, resolve_session_identity


# --- connection string ---


def test_entra_service_principal_connection_string():
    identity = entra_identity(auth="ActiveDirectoryServicePrincipal", uid="app-id-123")
    cs = build_connection_string(
        identity=identity,
        host="srv.database.windows.net",
        password="client-secret",
        database="Finance",
    )
    assert "Authentication=ActiveDirectoryServicePrincipal" in cs
    assert "UID=app-id-123" in cs
    assert "PWD=client-secret" in cs
    assert "Trusted_Connection" not in cs
    assert "SERVER=srv.database.windows.net" in cs
    assert "DATABASE=Finance" in cs
    assert "TrustServerCertificate=yes" in cs
    assert "ODBC Driver 18 for SQL Server" in cs
    assert "APP=SQL Server ODBC" in cs


def test_entra_system_managed_identity_has_no_uid_or_pwd():
    identity = entra_identity(auth="ActiveDirectoryManagedIdentity")
    cs = build_connection_string(identity=identity, host="h", password=None)
    assert "Authentication=ActiveDirectoryManagedIdentity" in cs
    assert "UID=" not in cs
    assert "PWD=" not in cs
    assert "Trusted_Connection" not in cs


def test_entra_user_assigned_managed_identity_carries_uid_only():
    identity = entra_identity(auth="ActiveDirectoryManagedIdentity", uid="client-guid")
    cs = build_connection_string(identity=identity, host="h", password=None)
    assert "Authentication=ActiveDirectoryManagedIdentity" in cs
    assert "UID=client-guid" in cs
    assert "PWD=" not in cs


def test_entra_password_method_connection_string():
    identity = entra_identity(auth="ActiveDirectoryPassword", uid="user@contoso.com")
    cs = build_connection_string(identity=identity, host="h", password="p")
    assert "Authentication=ActiveDirectoryPassword" in cs
    assert "UID=user@contoso.com" in cs
    assert "PWD=p" in cs


# --- secret resolution ---


class _FakeSecret:
    def get_password(self, login):
        return f"pw-for-{login}"


class _BoomSecret:
    def get_password(self, login):
        raise AssertionError("this Entra method must not fetch a secret")


def test_entra_service_principal_fetches_its_secret():
    identity = entra_identity(auth="ActiveDirectoryServicePrincipal", uid="app-id-123")
    assert resolve_password(identity, _FakeSecret()) == "pw-for-app-id-123"


def test_entra_password_fetches_its_secret():
    identity = entra_identity(auth="ActiveDirectoryPassword", uid="user@contoso.com")
    assert resolve_password(identity, _FakeSecret()) == "pw-for-user@contoso.com"


def test_entra_managed_identity_never_fetches_a_secret():
    identity = entra_identity(auth="ActiveDirectoryManagedIdentity", uid="client-guid")
    assert resolve_password(identity, _BoomSecret()) is None


def test_entra_default_never_fetches_a_secret():
    identity = entra_identity(auth="ActiveDirectoryDefault")
    assert resolve_password(identity, _BoomSecret()) is None


# --- identity builder ---


def test_entra_identity_fields():
    identity = entra_identity(auth="ActiveDirectoryServicePrincipal", uid="app-id-123")
    assert identity.kind == "entra"
    assert identity.realm == "entra"
    assert identity.auth == "ActiveDirectoryServicePrincipal"
    assert identity.login == "app-id-123"
    assert identity.principal == "app-id-123"


def test_entra_identity_principal_falls_back_to_method_when_no_uid():
    identity = entra_identity(auth="ActiveDirectoryManagedIdentity")
    assert identity.principal == "ActiveDirectoryManagedIdentity"
    assert identity.login is None


def test_entra_identity_rejects_unsupported_method():
    with pytest.raises(ValueError):
        entra_identity(auth="ActiveDirectoryInteractive")  # interactive UI flow, not for a server
    with pytest.raises(ValueError):
        entra_identity(auth="NotARealMethod")


# --- session selection ---


def test_resolve_session_identity_prefers_entra_when_configured():
    identity = resolve_session_identity(
        current_user="alice",
        integrated_account="integrated",
        sql_login="svc_reporting",
        entra_auth="ActiveDirectoryServicePrincipal",
        entra_uid="app-id-123",
    )
    assert identity.kind == "entra"
    assert identity.auth == "ActiveDirectoryServicePrincipal"
    assert identity.login == "app-id-123"


def test_resolve_session_identity_falls_back_to_sql_login():
    identity = resolve_session_identity(
        current_user="alice",
        integrated_account="integrated",
        sql_login="svc_reporting",
        entra_auth=None,
    )
    assert identity.kind == "sql_login"
    assert identity.realm == "svc_reporting"


def test_resolve_session_identity_falls_back_to_integrated():
    identity = resolve_session_identity(
        current_user="mcpsvc",
        integrated_account="mcpsvc",
        entra_auth=None,
    )
    assert identity.kind == "integrated"
