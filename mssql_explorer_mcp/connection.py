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

"""Building and opening live ODBC connections.

The connection-string builder is pure and unit-tested; opening a live connection
needs the ODBC driver and a reachable Instance, so `connect` imports pyodbc
lazily (it lives in the optional `mssql` extra) and is exercised by the
integration suite.

On-prem Instances use internal/self-signed certificates, so connections set
`TrustServerCertificate=yes` (ODBC Driver 18 encrypts by default).
"""

from __future__ import annotations

from mssql_explorer_mcp.identity import ENTRA_METHODS_WITH_SECRET, SessionIdentity
from mssql_explorer_mcp.secrets import SecretProvider

DEFAULT_DRIVER = "ODBC Driver 18 for SQL Server"

# Sent as the ODBC Application Name (APP=), surfaced as program_name in
# sys.dm_exec_sessions instead of the bare process name "Python".
APPLICATION_NAME = "SQL Server ODBC"


def build_connection_string(
    *,
    identity: SessionIdentity,
    host: str,
    password: str | None = None,
    database: str | None = None,
    driver: str = DEFAULT_DRIVER,
    trust_server_certificate: bool = True,
) -> str:
    """Build an ODBC connection string for the given identity and target."""
    parts = [f"DRIVER={{{driver}}}", f"SERVER={host}", f"APP={APPLICATION_NAME}"]
    if database:
        parts.append(f"DATABASE={database}")
    if identity.kind == "integrated":
        # integrated: the process's own Windows identity; no password is ever supplied.
        parts.append("Trusted_Connection=yes")
    elif identity.kind == "entra":
        # Microsoft Entra ID (Azure AD): the driver runs the auth flow named by
        # Authentication=. UID and PWD are supplied only where the method needs them
        # (a service principal or password method); managed-identity, default, and
        # integrated flows carry neither.
        parts.append(f"Authentication={identity.auth}")
        if identity.login:
            parts.append(f"UID={identity.login}")
        if password is not None:
            parts.append(f"PWD={password}")
    else:
        parts.append(f"UID={identity.login}")
        parts.append(f"PWD={password}")
    if trust_server_certificate:
        parts.append("TrustServerCertificate=yes")
    return ";".join(parts) + ";"


def resolve_password(
    identity: SessionIdentity, secret_provider: SecretProvider
) -> str | None:
    """Return the password to use, or None for an integrated session.

    The integrated path never fetches a secret, so the privileged account.s credential is never
    read or held by the application.
    """
    if identity.kind == "integrated":
        return None
    if identity.kind == "entra":
        if identity.auth in ENTRA_METHODS_WITH_SECRET:
            return secret_provider.get_password(identity.login)
        return None
    return secret_provider.get_password(identity.login)


def connect(
    *,
    identity: SessionIdentity,
    host: str,
    secret_provider: SecretProvider,
    database: str | None = None,
    timeout: int = 30,
):
    """Open a live ODBC connection for the given identity and target."""
    import pyodbc

    password = resolve_password(identity, secret_provider)
    connection_string = build_connection_string(
        identity=identity, host=host, password=password, database=database
    )
    return pyodbc.connect(connection_string, timeout=timeout)
