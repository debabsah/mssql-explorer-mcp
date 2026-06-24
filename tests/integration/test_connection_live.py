import pytest

pytestmark = pytest.mark.integration


def test_connect_opens_a_live_connection(live_conn):
    cur = live_conn.cursor()
    cur.execute("SELECT @@VERSION")
    assert "SQL Server" in cur.fetchone()[0]
