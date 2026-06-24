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
