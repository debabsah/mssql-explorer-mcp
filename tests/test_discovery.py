from mssql_explorer_mcp.discovery import list_instances
from mssql_explorer_mcp.registry import Database, Instance


def test_list_instances_projects_only_label_alias_realm():
    instances = [
        Instance(
            label="PRD-FIN",
            host="sql-finance.example.local",
            realm="integrated",
            databases=[
                Database(
                    name="Finance",
                    allow_schemas=["reporting"],
                    deny_objects=["reporting.vEmployeeSSN"],
                )
            ],
        )
    ]

    result = list_instances(instances)

    assert result == [
        {"label": "PRD-FIN", "dns_alias": "sql-finance.example.local", "realm": "integrated"}
    ]


def test_list_instances_does_not_leak_access_details():
    # deny_objects names are sensitive; discovery output must never carry them.
    instances = [
        Instance(
            label="PRD-FIN",
            host="sql-finance.example.local",
            realm="integrated",
            databases=[
                Database(name="Finance", deny_objects=["reporting.vEmployeeSSN"])
            ],
        )
    ]

    row = list_instances(instances)[0]

    assert set(row.keys()) == {"label", "dns_alias", "realm"}
    assert "databases" not in row
    assert "allow_schemas" not in row
    assert "deny_objects" not in row


def test_list_instances_empty_registry():
    assert list_instances([]) == []
