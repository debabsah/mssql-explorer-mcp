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

"""Session identity resolution (ADR 0001).

A session runs as exactly one identity, fixed at launch: either integrated (Windows
Integrated Authentication) when the process runs under that account, or a named
SQL Login otherwise. The realm string (used for registry access decisions and
discovery filtering) is "integrated" for an integrated session, or the login name for a
SQL-login session.

The realm answers "what access"; the principal answers "who". For an integrated
session the principal is the real privileged OS account (e.g. mcpsvc), which the
audit log records for accountability (ADR 0005) even though access uses the fixed
"integrated" realm. For a SQL-login session the principal is the login name.

The integrated connection path is Windows-only;
this module resolves which identity applies, and the SQL-login path is delivered
here.
"""

from __future__ import annotations

from dataclasses import dataclass

# The fixed realm label for an integrated session. It is intentionally
# decoupled from the OS account name used to detect the session: the privileged
# account may be named anything (e.g. EXAMPLE\mcpsvc via MSSQL_EXPLORER_INTEGRATED_ACCOUNT),
# but the realm the registry matches against is always "integrated".
INTEGRATED_REALM = "integrated"

# The fixed realm label for a Microsoft Entra ID (Azure AD) session. Like the
# integrated realm, it is decoupled from the specific principal: the registry
# tags Entra-reachable instances with `realm: entra`.
ENTRA_REALM = "entra"

# The Entra authentication methods supported, as ODBC Driver 18 Authentication
# values. ActiveDirectoryInteractive is intentionally excluded: it opens a browser
# MFA flow and is unsuitable for a non-interactive server or daemon.
SUPPORTED_ENTRA_METHODS = frozenset(
    {
        "ActiveDirectoryPassword",
        "ActiveDirectoryServicePrincipal",
        "ActiveDirectoryManagedIdentity",
        "ActiveDirectoryDefault",
        "ActiveDirectoryIntegrated",
    }
)

# Entra methods that supply a secret (a user password or a client secret) from the
# OS secret store. The others authenticate without one (managed identity, the
# default credential chain, and Windows-to-Entra single sign-on).
ENTRA_METHODS_WITH_SECRET = frozenset(
    {
        "ActiveDirectoryPassword",
        "ActiveDirectoryServicePrincipal",
    }
)


@dataclass(frozen=True)
class SessionIdentity:
    realm: str
    kind: str  # "integrated", "sql_login", or "entra"
    login: str | None = None
    principal: str | None = None  # the accountable OS/login identity, for the audit
    auth: str | None = None  # the ODBC Authentication method, for an "entra" session


def detect_identity(
    current_user: str, integrated_account: str = "integrated", sql_login: str | None = None
) -> SessionIdentity:
    """Resolve the session identity from the current OS account.

    Running as integrated -> Windows Integrated Authentication. Any other account ->
    the configured named SQL Login (required; a session is never identity-less).
    """
    if current_user.strip().lower() == integrated_account.strip().lower():
        return SessionIdentity(
            realm=INTEGRATED_REALM,
            kind="integrated",
            login=None,
            principal=current_user,
        )
    if not sql_login:
        raise ValueError(
            "a non-integrated session requires a configured SQL Login (none was provided)"
        )
    return SessionIdentity(
        realm=sql_login, kind="sql_login", login=sql_login, principal=sql_login
    )


def entra_identity(auth: str, uid: str | None = None) -> SessionIdentity:
    """Build a Microsoft Entra ID (Azure AD) session identity.

    `auth` is the ODBC Driver 18 Authentication method (for example
    `ActiveDirectoryServicePrincipal`). `uid` is the principal where the method
    needs one: the UPN for password auth, or the application/client id for a
    service principal or a user-assigned managed identity. Managed-identity,
    default, and integrated flows need no uid.
    """
    if auth not in SUPPORTED_ENTRA_METHODS:
        raise ValueError(
            f"unsupported Entra authentication method {auth!r}; "
            f"use one of {sorted(SUPPORTED_ENTRA_METHODS)}"
        )
    return SessionIdentity(
        realm=ENTRA_REALM,
        kind="entra",
        login=uid,
        principal=uid or auth,
        auth=auth,
    )


def resolve_session_identity(
    *,
    current_user: str,
    integrated_account: str = "integrated",
    sql_login: str | None = None,
    entra_auth: str | None = None,
    entra_uid: str | None = None,
) -> SessionIdentity:
    """Select the session identity from configuration.

    An explicit Entra method takes precedence; otherwise the identity is
    auto-detected as integrated (when running as the configured account) or a
    named SQL Login.
    """
    if entra_auth:
        return entra_identity(auth=entra_auth, uid=entra_uid)
    return detect_identity(
        current_user=current_user,
        integrated_account=integrated_account,
        sql_login=sql_login,
    )
