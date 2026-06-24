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

import pytest

from mssql_explorer_mcp import introspect

pytestmark = pytest.mark.integration


def test_list_tables_returns_tables_and_views(finance_conn):
    rows = introspect.list_tables(finance_conn, schema="reporting")
    by_name = {r["name"]: r for r in rows}
    assert by_name["Customer"]["type"] == "TABLE"
    assert by_name["Sales"]["type"] == "TABLE"
    assert by_name["vSales"]["type"] == "VIEW"


def test_describe_table_columns_nullability(finance_conn):
    d = introspect.describe_table(finance_conn, "reporting", "Sales")
    cols = {c["name"]: c for c in d["columns"]}
    assert cols["Id"]["nullable"] is False
    assert cols["Amount"]["nullable"] is True
    assert cols["Amount"]["type"] == "decimal"


def test_describe_table_primary_and_foreign_keys(finance_conn):
    d = introspect.describe_table(finance_conn, "reporting", "Sales")
    assert d["primary_key"] == ["Id"]
    fk = d["foreign_keys"][0]
    assert fk["column"] == "CustomerId"
    assert fk["ref_table"] == "Customer"
    assert fk["ref_column"] == "Id"


def test_describe_table_indexes(finance_conn):
    d = introspect.describe_table(finance_conn, "reporting", "Sales")
    names = {i["name"] for i in d["indexes"]}
    assert "IX_Sales_Region" in names


def test_get_definition_view(finance_conn):
    text = introspect.get_definition(finance_conn, "reporting", "vSales")
    assert text is not None
    assert "vSales" in text
    assert "FROM" in text.upper()


def test_get_definition_procedure(finance_conn):
    text = introspect.get_definition(finance_conn, "reporting", "spTopSales")
    assert text is not None
    assert "spTopSales" in text


def test_get_definition_returns_none_for_plain_table(finance_conn):
    assert introspect.get_definition(finance_conn, "reporting", "Sales") is None


def test_trace_lineage_upstream(finance_conn):
    lineage = introspect.trace_lineage(finance_conn, "reporting", "vSales")
    upstream = {(u["schema"], u["name"]) for u in lineage["upstream"]}
    assert ("reporting", "Sales") in upstream


def test_trace_lineage_downstream(finance_conn):
    lineage = introspect.trace_lineage(finance_conn, "reporting", "Sales")
    downstream = {(d["schema"], d["name"]) for d in lineage["downstream"]}
    assert ("reporting", "vSales") in downstream


def test_trace_lineage_flags_synonym(finance_conn):
    lineage = introspect.trace_lineage(finance_conn, "reporting", "vViaSyn")
    syn = [u for u in lineage["upstream"] if u["name"].lower() == "synsales"]
    assert syn and syn[0]["is_synonym"] is True


def test_trace_lineage_includes_linked_servers_key(finance_conn):
    lineage = introspect.trace_lineage(finance_conn, "reporting", "vSales")
    assert isinstance(lineage["linked_servers"], list)
