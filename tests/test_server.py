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

import json
from pathlib import Path

from mcp.shared.memory import create_connected_server_and_client_session as connect_session

from mssql_explorer_mcp.identity import SessionIdentity
from mssql_explorer_mcp.server import create_server

REGISTRY_YAML = """
instances:
  - label: PRD-FIN
    host: sql-finance.example.local
    realm: integrated
    databases:
      - name: Finance
        allow_schemas: [reporting]
        deny_objects: [reporting.vEmployeeSSN]
  - label: PRD-ETL
    host: sql-etl.example.local
    realm: svc_reporting
"""

IDENTITY = SessionIdentity(realm="integrated", kind="integrated", principal="mcpsvc")


class _FakeSecret:
    def get_password(self, login):
        return "unused"


def _registry(tmp_path: Path) -> Path:
    p = tmp_path / "instances.yaml"
    p.write_text(REGISTRY_YAML)
    return p


def _audit_records(tmp_path: Path) -> list[dict]:
    """All audit records written under tmp_path (tests use a single identity/day,
    so there is exactly one partition file)."""
    files = list((tmp_path / "audit_log").rglob("*.jsonl"))
    assert len(files) == 1, f"expected exactly 1 partition file, found {len(files)}: {files}"
    return [json.loads(line) for line in files[0].read_text(encoding="utf-8").splitlines()]


def _server(tmp_path: Path):
    return create_server(
        registry_path=_registry(tmp_path),
        audit_dir=tmp_path / "audit_log",
        identity=IDENTITY,
        secret_provider=_FakeSecret(),
    )


async def test_list_instances_tool_over_protocol(tmp_path):
    server = _server(tmp_path)
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool("list_instances", {})

    assert result.isError is False
    # Realm filtering: the integrated session sees only its own realm's Instances.
    assert result.structuredContent["result"] == [
        {"label": "PRD-FIN", "dns_alias": "sql-finance.example.local", "realm": "integrated"},
    ]


async def test_expected_tools_are_registered(tmp_path):
    server = _server(tmp_path)
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        tools = await client.list_tools()

    names = {t.name for t in tools.tools}
    assert {"list_instances", "list_databases", "set_default_target"} <= names


async def test_tool_call_writes_audit_record_with_resolved_identity(tmp_path):
    server = _server(tmp_path)
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        await client.call_tool("list_instances", {})

    rec = _audit_records(tmp_path)[0]
    assert rec["tool"] == "list_instances"
    assert rec["outcome"] == "ok"
    # The audit records the accountable principal (the real privileged OS account),
    # not the access realm: an integrated session's realm is "integrated" but the audit
    # must show mcpsvc for accountability (ADR 0005).
    assert rec["identity"] == "mcpsvc"
    assert "result" not in rec
    assert "rows" not in rec


async def test_set_default_target_tool(tmp_path):
    server = _server(tmp_path)
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool(
            "set_default_target", {"instance": "PRD-FIN", "database": "Finance"}
        )

    assert result.isError is False
    payload = json.loads(result.content[0].text)
    assert payload == {"default_instance": "PRD-FIN", "default_database": "Finance"}


async def test_run_query_rejects_hostile_sql_without_connecting(tmp_path):
    connected = []

    def spy_connect(**kwargs):
        connected.append(kwargs)
        raise AssertionError("a rejected query must never open a connection")

    server = create_server(
        registry_path=_registry(tmp_path),
        audit_dir=tmp_path / "audit_log",
        identity=IDENTITY,
        secret_provider=_FakeSecret(),
        connect_fn=spy_connect,
    )
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool(
            "run_query", {"sql": "DROP TABLE dbo.t", "instance": "PRD-FIN"}
        )

    assert result.isError is True  # rejection surfaces as an error with the reason
    assert connected == []  # gate ran before any connection
    rec = _audit_records(tmp_path)[-1]
    assert rec["tool"] == "run_query"
    assert rec["outcome"] == "rejected"
    assert rec["arguments"]["sql"] == "DROP TABLE dbo.t"
    assert "rows" not in rec
    assert "row_count" not in rec


def _spy_server(tmp_path, connected):
    def spy_connect(**kwargs):
        connected.append(kwargs)
        raise AssertionError("a refused call must never open a connection")

    return create_server(
        registry_path=_registry(tmp_path),
        audit_dir=tmp_path / "audit_log",
        identity=IDENTITY,
        secret_provider=_FakeSecret(),
        connect_fn=spy_connect,
    )


async def test_run_query_refuses_denied_object_before_executing(tmp_path):
    connected = []
    server = _spy_server(tmp_path, connected)
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool(
            "run_query",
            {
                "sql": "SELECT * FROM reporting.vEmployeeSSN",
                "instance": "PRD-FIN",
                "database": "Finance",
            },
        )

    assert result.isError is True
    assert connected == []  # access checked before any connection
    # the client-facing refusal is the uniform non-leaking message (the audit,
    # by contrast, correctly records the SQL the caller attempted)
    error_text = result.content[0].text.lower()
    assert "not reachable" in error_text
    assert "employeessn" not in error_text
    rec = _audit_records(tmp_path)[-1]
    assert rec["tool"] == "run_query"
    assert rec["outcome"] == "refused"


async def test_list_databases_refuses_cross_realm_instance(tmp_path):
    connected = []
    server = _spy_server(tmp_path, connected)  # IDENTITY realm is integrated
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool("list_databases", {"instance": "PRD-ETL"})

    assert result.isError is True  # PRD-ETL is realm svc_reporting, not integrated
    assert connected == []
    rec = _audit_records(tmp_path)[-1]
    assert rec["outcome"] == "refused"


async def test_describe_table_refuses_denied_object(tmp_path):
    connected = []
    server = _spy_server(tmp_path, connected)
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool(
            "describe_table",
            {
                "instance": "PRD-FIN",
                "database": "Finance",
                "schema": "reporting",
                "table": "vEmployeeSSN",
            },
        )

    assert result.isError is True
    assert connected == []  # denied object refused before any connection
    rec = _audit_records(tmp_path)[-1]
    assert rec["tool"] == "describe_table"
    assert rec["outcome"] == "refused"


async def test_get_definition_refuses_denied_object(tmp_path):
    connected = []
    server = _spy_server(tmp_path, connected)
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool(
            "get_definition",
            {
                "instance": "PRD-FIN",
                "database": "Finance",
                "schema": "reporting",
                "object_name": "vEmployeeSSN",
            },
        )

    assert result.isError is True
    assert connected == []
    rec = _audit_records(tmp_path)[-1]
    assert rec["tool"] == "get_definition"
    assert rec["outcome"] == "refused"


async def test_trace_lineage_refuses_denied_object(tmp_path):
    connected = []
    server = _spy_server(tmp_path, connected)
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool(
            "trace_lineage",
            {
                "instance": "PRD-FIN",
                "database": "Finance",
                "schema": "reporting",
                "object_name": "vEmployeeSSN",
            },
        )

    assert result.isError is True
    assert connected == []
    rec = _audit_records(tmp_path)[-1]
    assert rec["tool"] == "trace_lineage"
    assert rec["outcome"] == "refused"


async def test_profile_table_refuses_denied_object(tmp_path):
    connected = []
    server = _spy_server(tmp_path, connected)
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool(
            "profile_table",
            {
                "instance": "PRD-FIN",
                "database": "Finance",
                "schema": "reporting",
                "table": "vEmployeeSSN",
            },
        )

    assert result.isError is True
    assert connected == []
    rec = _audit_records(tmp_path)[-1]
    assert rec["tool"] == "profile_table"
    assert rec["outcome"] == "refused"


async def test_explain_query_rejects_hostile_sql_without_connecting(tmp_path):
    connected = []
    server = _spy_server(tmp_path, connected)
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool(
            "explain_query",
            {"sql": "DROP TABLE dbo.t", "instance": "PRD-FIN", "database": "Finance"},
        )

    assert result.isError is True
    assert connected == []
    rec = _audit_records(tmp_path)[-1]
    assert rec["tool"] == "explain_query"
    assert rec["outcome"] == "rejected"


async def test_explain_query_refuses_denied_object_without_connecting(tmp_path):
    connected = []
    server = _spy_server(tmp_path, connected)
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool(
            "explain_query",
            {
                "sql": "SELECT * FROM reporting.vEmployeeSSN",
                "instance": "PRD-FIN",
                "database": "Finance",
            },
        )

    assert result.isError is True
    assert connected == []
    rec = _audit_records(tmp_path)[-1]
    assert rec["tool"] == "explain_query"
    assert rec["outcome"] == "refused"


async def test_find_slow_queries_refuses_cross_realm_instance(tmp_path):
    connected = []
    server = _spy_server(tmp_path, connected)  # IDENTITY realm is integrated
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool("find_slow_queries", {"instance": "PRD-ETL"})

    assert result.isError is True  # PRD-ETL is realm svc_reporting
    assert connected == []
    rec = _audit_records(tmp_path)[-1]
    assert rec["tool"] == "find_slow_queries"
    assert rec["outcome"] == "refused"
