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

"""Unit tests for graceful degradation (no database needed)."""

from mssql_explorer_mcp import catalog


class _BoomConn:
    """A connection whose cursor raises, simulating a missing permission."""

    def cursor(self):
        class _Cur:
            def execute(self, *args, **kwargs):
                raise RuntimeError("VIEW SERVER STATE permission was denied")

        return _Cur()


def test_find_slow_queries_degrades_on_error():
    result = catalog.find_slow_queries(_BoomConn())
    assert result["available"] is False
    assert "permission" in result["note"].lower()


def test_index_health_degrades_on_error():
    result = catalog.index_health(_BoomConn())
    assert result["available"] is False


def test_list_jobs_degrades_on_error():
    result = catalog.list_jobs(_BoomConn())
    assert result["available"] is False


class _FakeCatalogConn:
    """Captures executed SQL; reports SSISDB present and returns canned rows by marker."""

    def __init__(self, rows_by_marker):
        self.rows_by_marker = rows_by_marker
        self.queries = []
        self._last = []

    def cursor(self):
        return self

    def execute(self, sql, *args):
        self.queries.append(sql)
        if "DB_ID('SSISDB')" in sql:
            self._last = [(1,)]  # SSISDB present
        else:
            self._last = []
            for marker, rows in self.rows_by_marker.items():
                if marker in sql:
                    self._last = rows
                    break
        return self

    def fetchone(self):
        return self._last[0]

    def fetchall(self):
        return self._last


def test_list_ssis_packages_query_construction():
    conn = _FakeCatalogConn({"catalog.packages": [("Load.dtsx", "SalesETL")]})
    result = catalog.list_ssis_packages(conn)
    assert result["available"] is True
    assert any("SSISDB.catalog.packages" in q for q in conn.queries)
    assert result["packages"] == [{"package": "Load.dtsx", "project": "SalesETL"}]


def test_list_ssis_executions_query_construction():
    conn = _FakeCatalogConn(
        {"catalog.executions": [(5, "Folder", "Proj", "Pkg.dtsx", "success", None)]}
    )
    result = catalog.list_ssis_executions(conn)
    assert result["available"] is True
    assert any("SSISDB.catalog.executions" in q for q in conn.queries)
    assert result["executions"][0]["status"] == "success"
