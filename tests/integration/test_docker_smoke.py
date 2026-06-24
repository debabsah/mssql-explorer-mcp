"""Integration smoke test: prove the Docker fixture and the connection seam work.

Skips cleanly when pyodbc is absent or the server is not reachable, so the
default unit run never depends on Docker. See tests/integration/README.md.
"""

import os

import pytest

pyodbc = pytest.importorskip("pyodbc")

pytestmark = pytest.mark.integration

SA_PASSWORD = os.environ.get("MSSQL_SA_PASSWORD", "Str0ng!Passw0rd")
HOST = os.environ.get("MSSQL_EXPLORER_TEST_HOST", "localhost,1433")
DRIVER = os.environ.get("MSSQL_EXPLORER_TEST_DRIVER", "ODBC Driver 18 for SQL Server")


def _connect():
    conn_str = (
        f"DRIVER={{{DRIVER}}};"
        f"SERVER={HOST};"
        f"UID=sa;PWD={SA_PASSWORD};"
        "TrustServerCertificate=yes;"  # internal/self-signed certs (ADR / PRD on-prem TLS)
    )
    try:
        return pyodbc.connect(conn_str, timeout=3)
    except pyodbc.Error as exc:  # driver missing or server down
        pytest.skip(f"Docker SQL Server not reachable for integration smoke: {exc}")


def test_docker_fixture_accepts_a_read_connection():
    conn = _connect()
    try:
        cur = conn.cursor()
        cur.execute("SELECT 1")
        assert cur.fetchone()[0] == 1
    finally:
        conn.close()
