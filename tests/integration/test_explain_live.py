import pytest

from mssql_explorer_mcp.explain import explain_query

pytestmark = pytest.mark.integration


def test_explain_returns_estimated_plan(finance_conn):
    result = explain_query(
        finance_conn, "SELECT Id, Amount FROM reporting.Sales WHERE Region = 'AK'"
    )
    assert "ShowPlanXML" in result["plan_xml"]
    assert len(result["operators"]) >= 1
    assert any(op["physical_op"] for op in result["operators"])


def test_explain_does_not_execute_the_query(finance_conn):
    # Under SHOWPLAN_XML the statement is not run, so no data rows come back;
    # an INSERT-shaped plan would also not modify anything. We assert the plan
    # is returned for a SELECT and that no result rows are produced.
    result = explain_query(finance_conn, "SELECT COUNT(*) FROM reporting.Sales")
    assert "rows" not in result
    assert result["plan_xml"].strip().startswith("<")
