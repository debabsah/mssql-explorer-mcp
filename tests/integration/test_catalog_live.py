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

from mssql_explorer_mcp import catalog

pytestmark = pytest.mark.integration


def test_find_slow_queries_returns_results(live_conn):
    result = catalog.find_slow_queries(live_conn, top=5)
    assert result["available"] is True
    assert isinstance(result["queries"], list)


def test_index_health_returns_structure(finance_conn):
    result = catalog.index_health(finance_conn, top=10)
    assert result["available"] is True
    assert isinstance(result["index_usage"], list)
    assert isinstance(result["missing_indexes"], list)


def test_list_jobs_returns_structure(live_conn):
    result = catalog.list_jobs(live_conn)
    assert result["available"] is True
    assert isinstance(result["jobs"], list)


def test_ssis_packages_degrades_without_ssisdb(live_conn):
    result = catalog.list_ssis_packages(live_conn)
    assert result["available"] is False  # Docker has no SSIS catalog
    assert "SSIS" in result["note"]


def test_ssis_executions_degrades_without_ssisdb(live_conn):
    result = catalog.list_ssis_executions(live_conn)
    assert result["available"] is False
