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

from mssql_explorer_mcp import profile

pytestmark = pytest.mark.integration


def test_profile_table_row_count_and_columns(finance_conn):
    p = profile.profile_table(finance_conn, "reporting", "Sales")
    assert p["row_count"] == 4
    cols = {c["column"]: c for c in p["columns"]}
    assert cols["Amount"]["nulls"] == 1
    assert cols["Amount"]["distinct"] == 3
    assert float(cols["Amount"]["min"]) == 50.0
    assert float(cols["Amount"]["max"]) == 200.0
    assert cols["Id"]["nulls"] == 0


def test_profile_column_distribution(finance_conn):
    p = profile.profile_column(finance_conn, "reporting", "Sales", "Region")
    assert p["count"] == 4
    assert p["distinct"] == 2
    assert p["nulls"] == 0
    top = {t["value"]: t["count"] for t in p["top_values"]}
    assert top["AK"] == 2
    assert top["WA"] == 2
