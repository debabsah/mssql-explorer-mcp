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

"""Schema introspection via catalog views.

Reads structure (tables/views, columns, keys, indexes) from INFORMATION_SCHEMA
and sys.* catalog views rather than EXEC-ing system procedures, so these tools
pass the read-only gate. Each function runs against a connection already opened
on the target Database.
"""

from __future__ import annotations


def list_tables(conn, schema: str | None = None) -> list[dict]:
    """List tables and views (optionally restricted to one schema)."""
    cur = conn.cursor()
    sql = "SELECT TABLE_SCHEMA, TABLE_NAME, TABLE_TYPE FROM INFORMATION_SCHEMA.TABLES"
    if schema:
        sql += " WHERE TABLE_SCHEMA = ?"
        sql += " ORDER BY TABLE_SCHEMA, TABLE_NAME"
        cur.execute(sql, schema)
    else:
        sql += " ORDER BY TABLE_SCHEMA, TABLE_NAME"
        cur.execute(sql)
    return [
        {"schema": s, "name": n, "type": "VIEW" if t == "VIEW" else "TABLE"}
        for s, n, t in cur.fetchall()
    ]


def describe_table(conn, schema: str, table: str) -> dict:
    """Return columns, primary key, foreign keys, and indexes for a table/view."""
    cur = conn.cursor()
    full = f"{schema}.{table}"

    cur.execute(
        "SELECT COLUMN_NAME, DATA_TYPE, IS_NULLABLE FROM INFORMATION_SCHEMA.COLUMNS "
        "WHERE TABLE_SCHEMA = ? AND TABLE_NAME = ? ORDER BY ORDINAL_POSITION",
        schema,
        table,
    )
    columns = [
        {"name": name, "type": dtype, "nullable": nullable == "YES"}
        for name, dtype, nullable in cur.fetchall()
    ]

    cur.execute(
        "SELECT kcu.COLUMN_NAME "
        "FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS tc "
        "JOIN INFORMATION_SCHEMA.KEY_COLUMN_USAGE kcu "
        "  ON tc.CONSTRAINT_NAME = kcu.CONSTRAINT_NAME "
        "  AND tc.TABLE_SCHEMA = kcu.TABLE_SCHEMA "
        "WHERE tc.CONSTRAINT_TYPE = 'PRIMARY KEY' "
        "  AND tc.TABLE_SCHEMA = ? AND tc.TABLE_NAME = ? "
        "ORDER BY kcu.ORDINAL_POSITION",
        schema,
        table,
    )
    primary_key = [row[0] for row in cur.fetchall()]

    cur.execute(
        "SELECT cpa.name, OBJECT_SCHEMA_NAME(fk.referenced_object_id), "
        "  OBJECT_NAME(fk.referenced_object_id), cref.name "
        "FROM sys.foreign_keys fk "
        "JOIN sys.foreign_key_columns fkc ON fkc.constraint_object_id = fk.object_id "
        "JOIN sys.columns cpa ON cpa.object_id = fkc.parent_object_id "
        "  AND cpa.column_id = fkc.parent_column_id "
        "JOIN sys.columns cref ON cref.object_id = fkc.referenced_object_id "
        "  AND cref.column_id = fkc.referenced_column_id "
        "WHERE fk.parent_object_id = OBJECT_ID(?)",
        full,
    )
    foreign_keys = [
        {"column": col, "ref_schema": rschema, "ref_table": rtable, "ref_column": rcol}
        for col, rschema, rtable, rcol in cur.fetchall()
    ]

    cur.execute(
        "SELECT name, is_unique, is_primary_key FROM sys.indexes "
        "WHERE object_id = OBJECT_ID(?) AND type > 0 ORDER BY name",
        full,
    )
    indexes = [
        {"name": name, "unique": bool(uniq), "primary_key": bool(pk)}
        for name, uniq, pk in cur.fetchall()
        if name is not None
    ]

    return {
        "columns": columns,
        "primary_key": primary_key,
        "foreign_keys": foreign_keys,
        "indexes": indexes,
    }


def get_definition(conn, schema: str, name: str) -> str | None:
    """Return the text definition of a view/procedure/function, or None if it has none."""
    cur = conn.cursor()
    cur.execute("SELECT OBJECT_DEFINITION(OBJECT_ID(?))", f"{schema}.{name}")
    row = cur.fetchone()
    return row[0] if row else None


def trace_lineage(conn, schema: str, name: str) -> dict:
    """Return upstream/downstream dependencies, flagging synonyms and cross-source refs.

    Linked-server (`referenced_server_name`) and cross-database references are
    flagged `cross_source`; synonym references are flagged `is_synonym`. Linked
    servers configured on the Instance are listed so cross-Instance origins are
    visible.
    """
    full = f"{schema}.{name}"
    cur = conn.cursor()

    cur.execute("SELECT SCHEMA_NAME(schema_id), name FROM sys.synonyms")
    synonyms = {(s.lower(), n.lower()) for s, n in cur.fetchall()}

    cur.execute(
        "SELECT referenced_server_name, referenced_database_name, "
        "referenced_schema_name, referenced_entity_name "
        "FROM sys.sql_expression_dependencies WHERE referencing_id = OBJECT_ID(?)",
        full,
    )
    upstream = []
    for server, db, sch, ent in cur.fetchall():
        is_synonym = bool(sch and ent and (sch.lower(), ent.lower()) in synonyms)
        upstream.append(
            {
                "server": server,
                "database": db,
                "schema": sch,
                "name": ent,
                "cross_source": bool(server) or bool(db),
                "is_synonym": is_synonym,
            }
        )

    cur.execute(
        "SELECT OBJECT_SCHEMA_NAME(referencing_id), OBJECT_NAME(referencing_id) "
        "FROM sys.sql_expression_dependencies WHERE referenced_id = OBJECT_ID(?)",
        full,
    )
    downstream = [{"schema": s, "name": n} for s, n in cur.fetchall()]

    cur.execute("SELECT name FROM sys.servers WHERE server_id <> 0")
    linked_servers = [row[0] for row in cur.fetchall()]

    return {
        "upstream": upstream,
        "downstream": downstream,
        "linked_servers": linked_servers,
    }

