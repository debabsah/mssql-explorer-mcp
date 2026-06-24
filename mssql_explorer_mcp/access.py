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

"""The access resolver: turns the registry into allow/deny decisions (ADR 0003).

Deny-by-default. An Instance is reachable only in its own realm; a Database only
if listed; a schema only if in `allow_schemas`; an object only if its schema is
allowed and it is not carved out by `deny_objects`. System Databases are always
hidden.

Every refusal uses one uniform, non-leaking message so a denial never reveals
whether an object exists, which schema denied it, or that an Instance lives in
another realm.

This is the registry (config) layer of access control. Statement-level checks
(rejecting EXEC, DML, etc.) are the read-only gate's job; see gate.py.
"""

from __future__ import annotations

from dataclasses import dataclass

from mssql_explorer_mcp.registry import Database, Instance

SYSTEM_DATABASES = {"master", "model", "msdb", "tempdb"}
NOT_REACHABLE = "not reachable as the current identity"


@dataclass(frozen=True)
class AccessDecision:
    allowed: bool
    reason: str | None = None


_ALLOW = AccessDecision(True)
_DENY = AccessDecision(False, NOT_REACHABLE)


class AccessResolver:
    def __init__(self, instances: list[Instance]):
        self._instances = list(instances)

    def visible_instances(self, realm: str) -> list[Instance]:
        """Instances reachable by the given session realm."""
        return [inst for inst in self._instances if inst.realm == realm]

    def is_database_allowed(
        self, realm: str, instance_label: str, database: str
    ) -> AccessDecision:
        if database.lower() in SYSTEM_DATABASES:
            return _DENY
        instance = self._find_instance(realm, instance_label)
        if instance is None:
            return _DENY
        if self._find_database(instance, database) is None:
            return _DENY
        return _ALLOW

    def is_object_allowed(
        self,
        realm: str,
        instance_label: str,
        database: str,
        schema: str,
        object_name: str,
    ) -> AccessDecision:
        if not self.is_database_allowed(realm, instance_label, database).allowed:
            return _DENY
        instance = self._find_instance(realm, instance_label)
        db = self._find_database(instance, database)  # present: database is allowed
        assert db is not None

        if schema.lower() not in {s.lower() for s in db.allow_schemas}:
            return _DENY
        denied = {obj.lower() for obj in db.deny_objects}
        if f"{schema}.{object_name}".lower() in denied:
            return _DENY
        return _ALLOW

    def authorize_query(
        self, realm: str, instance_label: str, default_database: str | None, refs
    ) -> AccessDecision:
        """Allow only if every referenced object is reachable.

        `refs` are ObjectRefs (catalog/schema/name). An unqualified schema
        defaults to dbo; an unqualified catalog falls back to the query's target
        database. With no database context, a referenced object cannot be
        verified and is denied.
        """
        for ref in refs:
            if not ref.name or not ref.name.strip():
                return _DENY  # an unresolved reference: fail closed, never skip
            database = ref.catalog or default_database
            if database is None:
                return _DENY
            schema = ref.schema or "dbo"
            if not self.is_object_allowed(
                realm, instance_label, database, schema, ref.name
            ).allowed:
                return _DENY
        return _ALLOW

    # -- internals -----------------------------------------------------------

    def _find_instance(self, realm: str, label: str) -> Instance | None:
        for inst in self._instances:
            if inst.realm == realm and inst.label == label:
                return inst
        return None

    @staticmethod
    def _find_database(instance: Instance, database: str) -> Database | None:
        for db in instance.databases:
            if db.name.lower() == database.lower():
                return db
        return None
