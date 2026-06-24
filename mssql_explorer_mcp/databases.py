"""Database discovery on a live connection.

System Databases (master/model/msdb/tempdb, the four with database_id <= 4) are
hidden by default so exploration is not cluttered.
"""

from __future__ import annotations


def list_databases(conn) -> list[str]:
    """Return user Database names on the connected Instance, system DBs hidden."""
    cur = conn.cursor()
    cur.execute("SELECT name FROM sys.databases WHERE database_id > 4 ORDER BY name")
    return [row[0] for row in cur.fetchall()]
