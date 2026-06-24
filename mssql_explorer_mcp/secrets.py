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
