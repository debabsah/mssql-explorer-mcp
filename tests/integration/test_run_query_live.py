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


async def test_run_query_returns_structured_rows(tmp_path, sa_identity, secret_provider):
    server = _server(tmp_path, sa_identity, secret_provider)
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool(
            "run_query", {"sql": "SELECT 1 AS n, 'x' AS s", "instance": "DEV"}
        )

    assert result.isError is False
    payload = json.loads(result.content[0].text)
    assert payload["columns"] == ["n", "s"]
    assert payload["rows"] == [[1, "x"]]
    assert payload["row_count"] == 1
    assert payload["truncated"] is False


async def test_run_query_applies_row_cap(tmp_path, sa_identity, secret_provider):
    server = _server(tmp_path, sa_identity, secret_provider)
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        result = await client.call_tool(
            "run_query",
            {
                "sql": "SELECT n FROM (VALUES (1),(2),(3),(4),(5)) AS t(n)",
                "instance": "DEV",
                "max_rows": 2,
            },
        )

    payload = json.loads(result.content[0].text)
    assert payload["row_count"] == 2
    assert payload["truncated"] is True


async def test_run_query_audits_sql_and_row_count_never_rows(
    tmp_path, sa_identity, secret_provider
):
    server = _server(tmp_path, sa_identity, secret_provider)
    async with connect_session(server._mcp_server) as client:
        await client.initialize()
        await client.call_tool(
            "run_query", {"sql": "SELECT 42 AS answer", "instance": "DEV"}
        )

    rec = _audit_records(tmp_path)[-1]
    assert rec["tool"] == "run_query"
    assert rec["arguments"]["sql"] == "SELECT 42 AS answer"
    assert rec["row_count"] == 1
    assert rec["identity"] == "sa"
    assert "rows" not in rec
    assert "columns" not in rec
