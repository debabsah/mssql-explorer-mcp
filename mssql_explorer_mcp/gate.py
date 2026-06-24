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

"""The read-only gate: the security boundary for ad-hoc SQL.

Candidate SQL is parsed with sqlglot's T-SQL dialect and allowed only if it is a
single read query (a `SELECT`, optionally with leading CTEs). Everything else is
rejected, and anything that fails to parse is rejected too (fail closed).

Parsing semantically (rather than matching strings) is what makes the gate robust
against evasion: comments cannot hide a second statement, and a CTE cannot wrap a
write (`WITH ... DELETE` parses with a Delete at the top, not a Select).

This is the v1 *soft* wall: v1 runs as an identity that can write, so read-only is
enforced here, not by the Database. The hard wall is a future read-only account
(ADR 0003).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import sqlglot
from sqlglot import exp

# sqlglot logs a warning when it falls back to parsing unsupported syntax as a
# Command (e.g. PRINT). We reject those anyway, so silence the noise.
logging.getLogger("sqlglot").setLevel(logging.ERROR)

_DML = (exp.Insert, exp.Update, exp.Delete, exp.Merge)
_DDL = (exp.Create, exp.Drop, exp.Alter, exp.TruncateTable)
_EXEC = (exp.Execute, exp.ExecuteSql)

# Functions that reach outside the gated connection or run shell commands.
_FORBIDDEN_FUNCTIONS = {"OPENROWSET", "OPENQUERY", "OPENDATASOURCE", "XP_CMDSHELL"}


@dataclass(frozen=True)
class GateDecision:
    allowed: bool
    reason: str | None = None


def _forbidden_functions_in(node: exp.Expression) -> list[str]:
    found = set()
    for sub in node.walk():
        if isinstance(sub, exp.Anonymous):
            name = str(sub.this).upper()
            if name in _FORBIDDEN_FUNCTIONS:
                found.add(name)
    return sorted(found)


def check_query(sql: str) -> GateDecision:
    """Return an allow/deny decision for a candidate query."""
    try:
        statements = [s for s in sqlglot.parse(sql, dialect="tsql") if s is not None]
    except Exception:
        return GateDecision(False, "could not parse the query; rejected for safety")

    if not statements:
        return GateDecision(False, "no SQL statement found")

    if len(statements) > 1:
        return GateDecision(
            False, "multiple statements are not allowed; submit a single read query"
        )

    top = statements[0]

    if not isinstance(top, exp.Select):
        if isinstance(top, _DML):
            return GateDecision(
                False,
                "data modification (INSERT/UPDATE/DELETE/MERGE) is not allowed; "
                "this server is read-only",
            )
        if isinstance(top, _DDL):
            return GateDecision(
                False, "schema changes (DDL) are not allowed; this server is read-only"
            )
        if isinstance(top, _EXEC):
            return GateDecision(
                False, "executing procedures or dynamic SQL is not allowed"
            )
        return GateDecision(False, "only a single SELECT read query is allowed")

    if top.args.get("into"):
        return GateDecision(
            False, "SELECT ... INTO creates a table and is not allowed"
        )

    if top.find(exp.NextValueFor) is not None:
        return GateDecision(
            False,
            "NEXT VALUE FOR advances a sequence (a durable write) and is not allowed",
        )

    forbidden = _forbidden_functions_in(top)
    if forbidden:
        return GateDecision(
            False,
            "remote or command functions are not allowed: " + ", ".join(forbidden),
        )

    for table in top.find_all(exp.Table):
        if len(table.parts) >= 4:
            return GateDecision(
                False,
                "four-part (linked server) names are not allowed; "
                "query one instance at a time",
            )

    return GateDecision(True)
