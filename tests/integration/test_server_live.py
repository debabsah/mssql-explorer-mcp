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

import pytest
from mcp.shared.memory import create_connected_server_and_client_session as connect_session

from mssql_explorer_mcp.server import create_server

pytestmark = pytest.mark.integration


def _audit_records(tmp_path):
    [path] = list((tmp_path / "audit_log").rglob("*.jsonl"))
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


REGISTRY_YAML = """
instances:
  - label: DEV
    host: localhost,1433
    realm: sa
    databases:
      - name: Finance
        allow_schemas: [reporting]
        deny_objects: [reporting.vEmployeeSSN]
"""


def _registry(tmp_path: Path) -> Path:
    p = tmp_path / "instances.yaml"
    p.write_text(REGISTRY_YAML)
    return p


def _server(tmp_path, sa_identity, secret_provider):
    return create_server(
        registry_path=_registry(tmp_path),
        audit_dir=tmp_path / "audit_log",
        identity=sa_identity,
        secret_provider=secret_provider,
    )


async def test_list_databases_over_protocol_live(
    tmp_path, sa_identity, secret_provider, sample_databases
):
    server = create_server(
        registry_path=_registry(tmp_path),
        audit_dir=tmp_path / "audit_log",
        identity=sa_identity,
        secret_provider=secret_provider,
    )

    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool("list_databases", {"instance": "DEV"})

    assert result.isError is False
    names = result.structuredContent["result"]
    assert "Finance" in names  # listed in the registry
    assert "Staging" not in names  # exists on the server but not allowed -> filtered out
    for system in ("master", "model", "msdb", "tempdb"):
        assert system not in names

    rec = _audit_records(tmp_path)[-1]
    assert rec["tool"] == "list_databases"
    assert rec["identity"] == "sa"
    assert rec["target"] == {"instance": "DEV", "database": None}


async def test_run_query_executes_allowed_object_live(
    tmp_path, sa_identity, secret_provider, seeded_finance
):
    server = _server(tmp_path, sa_identity, secret_provider)
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool(
            "run_query",
            {
                "sql": "SELECT Id, Region, Amount FROM reporting.Sales ORDER BY Id",
                "instance": "DEV",
                "database": "Finance",
            },
        )

    assert result.isError is False
    payload = json.loads(result.content[0].text)
    assert payload["columns"] == ["Id", "Region", "Amount"]
    assert payload["row_count"] == 4


async def test_list_tables_applies_allow_rules_live(
    tmp_path, sa_identity, secret_provider, seeded_finance
):
    server = _server(tmp_path, sa_identity, secret_provider)
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool(
            "list_tables", {"instance": "DEV", "database": "Finance"}
        )

    names = {t["name"] for t in result.structuredContent["result"]}
    assert {"Customer", "Sales", "vSales"} <= names
    assert "vEmployeeSSN" not in names  # denied by deny_objects
    assert "People" not in names  # hr schema is not allowed


async def test_describe_table_live(
    tmp_path, sa_identity, secret_provider, seeded_finance
):
    server = _server(tmp_path, sa_identity, secret_provider)
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool(
            "describe_table",
            {
                "instance": "DEV",
                "database": "Finance",
                "schema": "reporting",
                "table": "Sales",
            },
        )

    assert result.isError is False
    payload = json.loads(result.content[0].text)
    assert payload["primary_key"] == ["Id"]
    assert any(c["name"] == "Amount" and c["nullable"] for c in payload["columns"])
    assert payload["foreign_keys"][0]["ref_table"] == "Customer"


async def test_get_definition_live(
    tmp_path, sa_identity, secret_provider, seeded_finance
):
    server = _server(tmp_path, sa_identity, secret_provider)
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool(
            "get_definition",
            {
                "instance": "DEV",
                "database": "Finance",
                "schema": "reporting",
                "object_name": "vSales",
            },
        )

    assert result.isError is False
    payload = json.loads(result.content[0].text)
    assert "vSales" in payload["definition"]
    assert "Sales" in payload["definition"]


async def test_trace_lineage_live(
    tmp_path, sa_identity, secret_provider, seeded_finance
):
    server = _server(tmp_path, sa_identity, secret_provider)
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool(
            "trace_lineage",
            {
                "instance": "DEV",
                "database": "Finance",
                "schema": "reporting",
                "object_name": "vSales",
            },
        )

    payload = json.loads(result.content[0].text)
    upstream = {(u["schema"], u["name"]): u for u in payload["upstream"]}
    assert ("reporting", "Sales") in upstream
    assert upstream[("reporting", "Sales")]["reachable"] is True  # marked, not dropped
    assert isinstance(payload["linked_servers"], list)


async def test_profile_table_live(
    tmp_path, sa_identity, secret_provider, seeded_finance
):
    server = _server(tmp_path, sa_identity, secret_provider)
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool(
            "profile_table",
            {"instance": "DEV", "database": "Finance", "schema": "reporting", "table": "Sales"},
        )

    payload = json.loads(result.content[0].text)
    assert payload["row_count"] == 4
    amount = next(c for c in payload["columns"] if c["column"] == "Amount")
    assert amount["nulls"] == 1


async def test_profile_column_live(
    tmp_path, sa_identity, secret_provider, seeded_finance
):
    server = _server(tmp_path, sa_identity, secret_provider)
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool(
            "profile_column",
            {
                "instance": "DEV",
                "database": "Finance",
                "schema": "reporting",
                "table": "Sales",
                "column": "Region",
            },
        )

    payload = json.loads(result.content[0].text)
    assert payload["distinct"] == 2
    top = {t["value"]: t["count"] for t in payload["top_values"]}
    assert top["AK"] == 2


async def test_explain_query_live(tmp_path, sa_identity, secret_provider, seeded_finance):
    server = _server(tmp_path, sa_identity, secret_provider)
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool(
            "explain_query",
            {
                "sql": "SELECT Id, Amount FROM reporting.Sales WHERE Region = 'AK'",
                "instance": "DEV",
                "database": "Finance",
            },
        )

    assert result.isError is False
    payload = json.loads(result.content[0].text)
    assert "ShowPlanXML" in payload["plan_xml"]
    assert len(payload["operators"]) >= 1


async def test_find_slow_queries_live(tmp_path, sa_identity, secret_provider):
    server = _server(tmp_path, sa_identity, secret_provider)
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool("find_slow_queries", {"instance": "DEV", "top": 5})

    payload = json.loads(result.content[0].text)
    assert payload["available"] is True
    assert isinstance(payload["queries"], list)


async def test_list_ssis_packages_degrades_live(tmp_path, sa_identity, secret_provider):
    server = _server(tmp_path, sa_identity, secret_provider)
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool("list_ssis_packages", {"instance": "DEV"})

    payload = json.loads(result.content[0].text)
    assert payload["available"] is False  # no SSIS catalog on Docker
