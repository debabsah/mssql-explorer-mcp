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

"""Per-session state: a default target so tools need not repeat Instance/Database."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class SessionState:
    default_instance: str | None = None
    default_database: str | None = None

    def set_default_target(
        self, instance: str | None = None, database: str | None = None
    ) -> None:
        if instance is not None:
            self.default_instance = instance
        if database is not None:
            self.default_database = database

    def resolve_instance(self, instance: str | None = None) -> str | None:
        return instance if instance is not None else self.default_instance

    def resolve_database(self, database: str | None = None) -> str | None:
        return database if database is not None else self.default_database
