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
