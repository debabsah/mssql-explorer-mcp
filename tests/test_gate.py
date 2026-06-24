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

"""Exhaustive table-driven tests for the read-only gate (the security boundary)."""

import pytest

from mssql_explorer_mcp.gate import check_query

ALLOWED = [
    "SELECT 1",
    "select 1",
    "SeLeCt 1",
    "SELECT 1;",  # trailing semicolon is still a single statement
    "  SELECT 1 ;  ",
    "SELECT * FROM dbo.Customers WHERE Region = 'AK'",
    "SELECT c.Name, COUNT(*) FROM dbo.Orders o JOIN dbo.Customers c ON o.CustomerId = c.Id GROUP BY c.Name",
    "WITH c AS (SELECT 1 AS n) SELECT n FROM c",
    "WITH a AS (SELECT 1 AS x), b AS (SELECT 2 AS y) SELECT * FROM a CROSS JOIN b",
    "SELECT (SELECT TOP 1 Id FROM dbo.t) AS x",
    "SELECT * FROM dbo.Orders FOR JSON AUTO",
    "SELECT 1 -- ; DROP TABLE dbo.t",  # the DROP is commented out, so it is inert
    "SELECT GETDATE()",  # a built-in scalar function is fine
    "SELECT * FROM Finance.reporting.vSales",  # a 3-part name (cross-database, same instance) is fine
]

REJECTED = [
    # (sql, keyword expected somewhere in the reason)
    ("INSERT INTO dbo.t VALUES (1)", "modification"),
    ("UPDATE dbo.t SET x = 1", "modification"),
    ("DELETE FROM dbo.t", "modification"),
    ("MERGE dbo.t AS a USING dbo.s AS b ON a.id=b.id WHEN MATCHED THEN UPDATE SET a.x=b.x", "modification"),
    # CTE-wrapped DML must not slip through as a "read" query
    ("WITH c AS (SELECT 1) DELETE FROM dbo.t WHERE id IN (SELECT 1 FROM c)", "modification"),
    ("WITH c AS (SELECT 1 AS id) INSERT INTO dbo.t SELECT id FROM c", "modification"),
    ("CREATE TABLE dbo.t (id int)", "schema"),
    ("DROP TABLE dbo.t", "schema"),
    ("ALTER TABLE dbo.t ADD c int", "schema"),
    ("TRUNCATE TABLE dbo.t", "schema"),
    ("SELECT * INTO dbo.t2 FROM dbo.t1", "into"),
    ("EXEC sp_who", "execut"),
    ("EXECUTE dbo.myproc", "execut"),
    ("EXEC sp_executesql N'SELECT 1'", "execut"),
    ("EXEC xp_cmdshell 'dir'", "execut"),
    ("SELECT * FROM OPENROWSET('SQLNCLI', 'x', 'SELECT 1')", "remote"),
    ("SELECT * FROM OPENQUERY(srv, 'SELECT 1')", "remote"),
    ("SELECT a.* FROM OPENDATASOURCE('SQLNCLI', 'x').d.s.t AS a", "remote"),
    # NEXT VALUE FOR advances a sequence: a durable write, not a read.
    ("SELECT NEXT VALUE FOR dbo.OrderSeq", "sequence"),
    # A four-part name reaches another instance through a linked server, outside
    # the gated connection, the same risk class as OPENQUERY.
    ("SELECT * FROM [OtherServer].OtherDb.dbo.Customers", "linked server"),
    ("SELECT 1; DROP TABLE dbo.t", "multiple"),
    ("SELECT 1 /* c */ ; DROP TABLE dbo.t", "multiple"),
    ("DECLARE @x int; SELECT @x", "multiple"),
    ("GRANT SELECT ON dbo.t TO someone", "select"),  # non-read statement -> fallback
    ("USE master", "select"),
    ("WAITFOR DELAY '00:00:05'", "parse"),  # unparseable here -> fail closed
    ("", "no sql"),
    ("   ", "no sql"),
    ("NOT SQL AT ALL ;;;", "parse"),
]


@pytest.mark.parametrize("sql", ALLOWED)
def test_allows_read_queries(sql):
    decision = check_query(sql)
    assert decision.allowed is True, (sql, decision.reason)
    assert decision.reason is None


@pytest.mark.parametrize("sql,keyword", REJECTED)
def test_rejects_non_read_queries(sql, keyword):
    decision = check_query(sql)
    assert decision.allowed is False, sql
    assert decision.reason is not None
    assert keyword.lower() in decision.reason.lower(), (sql, decision.reason)
