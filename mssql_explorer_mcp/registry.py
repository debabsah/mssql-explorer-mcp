"""Loads the static instances.yaml registry into typed objects.

This module only parses the registry. Turning it into allow/deny decisions and
realm filtering is the access resolver (a later slice); see ADR 0003.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Database:
    """A Database carve-out within an Instance (the access-control contract)."""

    name: str
    allow_schemas: list[str] = field(default_factory=list)
    deny_objects: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Instance:
    """A registered SQL Server Instance reached by its DNS alias (`host`)."""

    label: str
    host: str
    realm: str
    databases: list[Database] = field(default_factory=list)


def load_registry(path: str | Path) -> list[Instance]:
    """Parse the registry YAML at `path` into a list of Instances."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    instances: list[Instance] = []
    for raw in data.get("instances") or []:
        databases = [
            Database(
                name=raw_db["name"],
                allow_schemas=list(raw_db.get("allow_schemas") or []),
                deny_objects=list(raw_db.get("deny_objects") or []),
            )
            for raw_db in (raw.get("databases") or [])
        ]
        instances.append(
            Instance(
                label=raw["label"],
                host=raw["host"],
                realm=raw["realm"],
                databases=databases,
            )
        )
    return instances
