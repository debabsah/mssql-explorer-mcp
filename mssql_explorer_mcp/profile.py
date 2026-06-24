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

"""Data profiling: row counts and per-column summaries.

Read-only aggregations. Schema/table/column names are validated by the access
resolver before these run, and are additionally bracket-quoted here so they
cannot break out of the identifier position.
"""

from __future__ import annotations

from mssql_explorer_mcp.query import _coerce


def _qi(identifier: str) -> str:
    """Bracket-quote an identifier (escaping embedded closing brackets)."""
    return "[" + identifier.replace("]", "]]") + "]"


def _columns(cur, schema: str, table: str) -> list[str]:
    cur.execute(
        "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS "
        "WHERE TABLE_SCHEMA = ? AND TABLE_NAME = ? ORDER BY ORDINAL_POSITION",
        schema,
        table,
    )
    return [row[0] for row in cur.fetchall()]


def profile_table(conn, schema: str, table: str) -> dict:
    """Row count plus per-column null/distinct/min/max."""
    qt = f"{_qi(schema)}.{_qi(table)}"
    cur = conn.cursor()
    cur.execute(f"SELECT COUNT(*) FROM {qt}")
    row_count = cur.fetchone()[0]

    columns = []
    for col in _columns(cur, schema, table):
        qc = _qi(col)
        nulls_distinct = f"SUM(CASE WHEN {qc} IS NULL THEN 1 ELSE 0 END), COUNT(DISTINCT {qc})"
        try:
            cur.execute(f"SELECT {nulls_distinct}, MIN({qc}), MAX({qc}) FROM {qt}")
            nulls, distinct, mn, mx = cur.fetchone()
        except Exception:
            # some types (xml, text, ...) do not support MIN/MAX
            cur.execute(f"SELECT {nulls_distinct} FROM {qt}")
            nulls, distinct = cur.fetchone()
            mn = mx = None
        columns.append(
            {
                "column": col,
                "nulls": int(nulls or 0),
                "distinct": int(distinct or 0),
                "min": _coerce(mn),
                "max": _coerce(mx),
            }
        )
    return {"row_count": row_count, "columns": columns}


def profile_column(conn, schema: str, table: str, column: str, top: int = 5) -> dict:
    """Distribution summary for one column: counts, min/max, and top values."""
    qt = f"{_qi(schema)}.{_qi(table)}"
    qc = _qi(column)
    cur = conn.cursor()
    try:
        cur.execute(
            f"SELECT COUNT(*), SUM(CASE WHEN {qc} IS NULL THEN 1 ELSE 0 END), "
            f"COUNT(DISTINCT {qc}), MIN({qc}), MAX({qc}) FROM {qt}"
        )
        total, nulls, distinct, mn, mx = cur.fetchone()
    except Exception:
        cur.execute(
            f"SELECT COUNT(*), SUM(CASE WHEN {qc} IS NULL THEN 1 ELSE 0 END), "
            f"COUNT(DISTINCT {qc}) FROM {qt}"
        )
        total, nulls, distinct = cur.fetchone()
        mn = mx = None

    cur.execute(
        f"SELECT TOP (?) {qc}, COUNT(*) FROM {qt} WHERE {qc} IS NOT NULL "
        f"GROUP BY {qc} ORDER BY COUNT(*) DESC",
        top,
    )
    top_values = [{"value": _coerce(v), "count": c} for v, c in cur.fetchall()]

    return {
        "count": total,
        "nulls": int(nulls or 0),
        "distinct": int(distinct or 0),
        "min": _coerce(mn),
        "max": _coerce(mx),
        "top_values": top_values,
    }
