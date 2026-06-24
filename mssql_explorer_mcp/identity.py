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


@dataclass(frozen=True)
class SessionIdentity:
    realm: str
    kind: str  # "integrated" or "sql_login"
    login: str | None = None
    principal: str | None = None  # the accountable OS/login identity, for the audit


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
