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

from mssql_explorer_mcp.connection import build_connection_string, resolve_password
from mssql_explorer_mcp.identity import SessionIdentity


class _BoomSecret:
    def get_password(self, login):
        raise AssertionError("integrated identity must not fetch a secret")


class _FakeSecret:
    def get_password(self, login):
        return f"pw-for-{login}"


def test_integrated_identity_never_fetches_a_secret():
    identity = SessionIdentity(realm="integrated", kind="integrated")
    assert resolve_password(identity, _BoomSecret()) is None


def test_sql_login_identity_fetches_its_password():
    identity = SessionIdentity(realm="svc_reporting", kind="sql_login", login="svc_reporting")
    assert resolve_password(identity, _FakeSecret()) == "pw-for-svc_reporting"


def test_sql_login_connection_string_carries_uid_pwd_and_trust():
    identity = SessionIdentity(realm="svc_reporting", kind="sql_login", login="svc_reporting")
    cs = build_connection_string(
        identity=identity, host="localhost,1433", password="secret", database="Finance"
    )
    assert "SERVER=localhost,1433" in cs
    assert "DATABASE=Finance" in cs
    assert "UID=svc_reporting" in cs
    assert "PWD=secret" in cs
    assert "TrustServerCertificate=yes" in cs
    assert "ODBC Driver 18 for SQL Server" in cs


def test_integrated_connection_string_never_carries_a_password():
    # the privileged account.s credential is never supplied to the application.
    identity = SessionIdentity(realm="integrated", kind="integrated", login=None)
    cs = build_connection_string(identity=identity, host="sql-finance.example.local")
    assert "Trusted_Connection=yes" in cs
    assert "PWD=" not in cs
    assert "UID=" not in cs


def test_connection_string_omits_database_when_not_given():
    identity = SessionIdentity(realm="integrated", kind="integrated")
    cs = build_connection_string(identity=identity, host="h")
    assert "DATABASE=" not in cs


def test_connection_string_sets_application_name():
    # Sent as the ODBC Application Name; surfaces as program_name in
    # sys.dm_exec_sessions instead of the bare process name "Python".
    identity = SessionIdentity(realm="integrated", kind="integrated")
    cs = build_connection_string(identity=identity, host="h")
    assert "APP=SQL Server ODBC" in cs
