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

from mssql_explorer_mcp.databases import list_databases

pytestmark = pytest.mark.integration


def test_list_databases_returns_user_dbs_and_hides_system(live_conn, sample_databases):
    names = list_databases(live_conn)
    assert "Finance" in names
    assert "Staging" in names
    for system in ("master", "model", "msdb", "tempdb"):
        assert system not in names
