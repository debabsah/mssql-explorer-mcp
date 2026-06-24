"""Secret provider: SQL Login passwords from the OS keyring (ADR 0001/0004).

Passwords live in the OS credential store (Windows Credential Manager via DPAPI
under the unprivileged account; macOS Keychain in dev), never in config files. integrated
sessions need no stored secret.
"""

from __future__ import annotations

from typing import Protocol

import keyring


class SecretProvider(Protocol):
    def get_password(self, login: str) -> str: ...


class KeyringSecretProvider:
    SERVICE = "mssql-explorer-mcp"

    def get_password(self, login: str) -> str:
        password = keyring.get_password(self.SERVICE, login)
        if password is None:
            raise LookupError(
                f"no stored password for SQL Login '{login}'; "
                f"set one in the OS keyring under service '{self.SERVICE}'"
            )
        return password
