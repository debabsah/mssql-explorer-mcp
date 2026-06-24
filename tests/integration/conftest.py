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

"""Shared fixtures for the live integration suite (Docker SQL Server)."""

import os

import pytest

from mssql_explorer_mcp.connection import connect
from mssql_explorer_mcp.identity import SessionIdentity

SA_PASSWORD = os.environ.get("MSSQL_SA_PASSWORD", "Str0ng!Passw0rd")
HOST = os.environ.get("MSSQL_EXPLORER_TEST_HOST", "localhost,1433")


class StaticSecret:
    """A SecretProvider that returns a fixed password (tests only, no keyring)."""

    def __init__(self, password: str):
        self._password = password

    def get_password(self, login: str) -> str:
        return self._password


@pytest.fixture(scope="session")
def sa_identity() -> SessionIdentity:
    # The Docker Instance is a SQL Login target (same code path as the real
    # SQL-login realm); its login is "sa".
    return SessionIdentity(realm="sa", kind="sql_login", login="sa")


@pytest.fixture(scope="session")
def secret_provider() -> StaticSecret:
    return StaticSecret(SA_PASSWORD)


@pytest.fixture(scope="session")
def live_conn(sa_identity, secret_provider):
    pyodbc = pytest.importorskip("pyodbc")
    try:
        conn = connect(
            identity=sa_identity, host=HOST, secret_provider=secret_provider, timeout=5
        )
    except pyodbc.Error as exc:
        pytest.skip(f"SQL Server not reachable for integration tests: {exc}")
    conn.autocommit = True  # allow CREATE DATABASE in setup fixtures
    yield conn
    conn.close()


@pytest.fixture(scope="session")
def sample_databases(live_conn):
    """Ensure a couple of known user Databases exist."""
    cur = live_conn.cursor()
    for db in ("Finance", "Staging"):
        cur.execute(f"IF DB_ID(N'{db}') IS NULL CREATE DATABASE [{db}]")
    return ["Finance", "Staging"]


_SEED = [
    "IF SCHEMA_ID('reporting') IS NULL EXEC('CREATE SCHEMA reporting')",
    "IF SCHEMA_ID('hr') IS NULL EXEC('CREATE SCHEMA hr')",
    "IF OBJECT_ID('reporting.Customer') IS NULL "
    "CREATE TABLE reporting.Customer (Id int NOT NULL PRIMARY KEY, Name nvarchar(100) NOT NULL)",
    "IF OBJECT_ID('reporting.Sales') IS NULL "
    "CREATE TABLE reporting.Sales (Id int NOT NULL PRIMARY KEY, "
    "CustomerId int NULL REFERENCES reporting.Customer(Id), "
    "Region nvarchar(20) NULL, Amount decimal(10,2) NULL)",
    "IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_Sales_Region' "
    "AND object_id = OBJECT_ID('reporting.Sales')) "
    "CREATE INDEX IX_Sales_Region ON reporting.Sales(Region)",
    "IF OBJECT_ID('reporting.vSales') IS NULL "
    "EXEC('CREATE VIEW reporting.vSales AS SELECT Id, Region, Amount FROM reporting.Sales')",
    "IF OBJECT_ID('reporting.spTopSales') IS NULL "
    "EXEC('CREATE PROCEDURE reporting.spTopSales AS "
    "SELECT TOP 5 Id, Amount FROM reporting.Sales ORDER BY Amount DESC')",
    "IF OBJECT_ID('reporting.vEmployeeSSN') IS NULL "
    "EXEC('CREATE VIEW reporting.vEmployeeSSN AS SELECT 1 AS Fake')",
    "IF OBJECT_ID('reporting.synSales') IS NULL "
    "EXEC('CREATE SYNONYM reporting.synSales FOR reporting.Sales')",
    "IF OBJECT_ID('reporting.vViaSyn') IS NULL "
    "EXEC('CREATE VIEW reporting.vViaSyn AS SELECT Id FROM reporting.synSales')",
    "IF OBJECT_ID('hr.People') IS NULL "
    "CREATE TABLE hr.People (Id int NOT NULL PRIMARY KEY, SSN nvarchar(20) NULL)",
    "IF NOT EXISTS (SELECT 1 FROM reporting.Customer) "
    "INSERT INTO reporting.Customer (Id, Name) VALUES (1, 'Acme'), (2, 'Globex')",
    "IF NOT EXISTS (SELECT 1 FROM reporting.Sales) "
    "INSERT INTO reporting.Sales (Id, CustomerId, Region, Amount) VALUES "
    "(1, 1, 'AK', 100.00), (2, 1, 'AK', 200.00), (3, 2, 'WA', NULL), (4, 2, 'WA', 50.00)",
]


@pytest.fixture(scope="session")
def seeded_finance(sample_databases, sa_identity, secret_provider):
    """Seed a known schema in the Finance Database for the structured-tool tests."""
    conn = connect(
        identity=sa_identity, host=HOST, secret_provider=secret_provider, database="Finance"
    )
    conn.autocommit = True
    cur = conn.cursor()
    for stmt in _SEED:
        cur.execute(stmt)
    conn.close()
    return "Finance"


@pytest.fixture
def finance_conn(seeded_finance, sa_identity, secret_provider):
    """An open connection to the seeded Finance Database (for raw introspection)."""
    conn = connect(
        identity=sa_identity, host=HOST, secret_provider=secret_provider, database="Finance"
    )
    yield conn
    conn.close()
