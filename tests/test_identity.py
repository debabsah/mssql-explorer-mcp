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

import pytest

from mssql_explorer_mcp.identity import detect_identity


def test_integrated_user_gets_integrated_identity():
    identity = detect_identity(current_user="integrated", integrated_account="integrated", sql_login="svc_reporting")
    assert identity.kind == "integrated"
    assert identity.realm == "integrated"
    assert identity.login is None


def test_integrated_match_is_case_insensitive():
    # Windows account names are case-insensitive.
    identity = detect_identity(current_user="INTEGRATED", integrated_account="integrated", sql_login="svc_reporting")
    assert identity.kind == "integrated"
    assert identity.realm == "integrated"


def test_integrated_realm_is_integrated_even_when_account_named_differently():
    # The integrated realm is the fixed label "integrated", independent of the OS account
    # name used to detect it. On the work machine the privileged account is mcpsvc
    # (MSSQL_EXPLORER_INTEGRATED_ACCOUNT=mcpsvc), but the realm must still be "integrated" so it
    # matches the registry's `realm: integrated` instances.
    identity = detect_identity(current_user="mcpsvc", integrated_account="mcpsvc")
    assert identity.kind == "integrated"
    assert identity.realm == "integrated"
    assert identity.login is None


def test_integrated_principal_is_the_real_os_account():
    # Access control uses the fixed realm "integrated", but the audit needs the actual
    # privileged OS account for accountability (ADR 0005). That account is the
    # principal: the realm answers "what access", the principal answers "who".
    identity = detect_identity(current_user="mcpsvc", integrated_account="mcpsvc")
    assert identity.realm == "integrated"
    assert identity.principal == "mcpsvc"


def test_sql_login_principal_is_the_login_name():
    identity = detect_identity(
        current_user="appuser", integrated_account="integrated", sql_login="svc_reporting"
    )
    assert identity.realm == "svc_reporting"
    assert identity.principal == "svc_reporting"


def test_regular_user_gets_sql_login_identity():
    identity = detect_identity(
        current_user="alice", integrated_account="integrated", sql_login="svc_reporting"
    )
    assert identity.kind == "sql_login"
    assert identity.realm == "svc_reporting"  # a SQL-login session's realm is the login name
    assert identity.login == "svc_reporting"


def test_regular_user_without_a_sql_login_is_an_error():
    with pytest.raises(ValueError):
        detect_identity(current_user="alice", integrated_account="integrated", sql_login=None)
