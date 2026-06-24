import pytest

from mssql_explorer_mcp.databases import list_databases

pytestmark = pytest.mark.integration


def test_list_databases_returns_user_dbs_and_hides_system(live_conn, sample_databases):
    names = list_databases(live_conn)
    assert "Finance" in names
    assert "Staging" in names
    for system in ("master", "model", "msdb", "tempdb"):
        assert system not in names
