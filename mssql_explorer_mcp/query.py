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

"""Executing a bounded read query against a live connection.

The gate (gate.py) decides whether a query may run; the bounds (bounds.py) decide
how much it may return. This module applies the resolved bounds to a live cursor:
a query timeout and a row cap (it fetches one extra row to report truncation).
Values are coerced to JSON-safe types so a result never fails to serialize.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal


@dataclass
class QueryResult:
    columns: list[str]
    rows: list[list]
    row_count: int
    truncated: bool


def _coerce(value):
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).hex()
    return str(value)


def execute_read_query(conn, sql: str, row_cap: int, timeout_s: int) -> QueryResult:
    """Run an already-gated read query, bounded by a timeout and a row cap."""
    conn.timeout = timeout_s
    cur = conn.cursor()
    cur.execute(sql)
    columns = [d[0] for d in cur.description] if cur.description else []
    # Fetch one beyond the cap so we can tell the caller the result was truncated.
    fetched = cur.fetchmany(row_cap + 1)
    truncated = len(fetched) > row_cap
    rows = [[_coerce(v) for v in row] for row in fetched[:row_cap]]
    return QueryResult(
        columns=columns, rows=rows, row_count=len(rows), truncated=truncated
    )
