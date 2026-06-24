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

from mssql_explorer_mcp.sqlrefs import ObjectRef, referenced_objects


def test_unqualified_table():
    assert referenced_objects("SELECT * FROM Orders") == [ObjectRef(None, None, "Orders")]


def test_schema_qualified_table():
    assert referenced_objects("SELECT * FROM reporting.vSales") == [
        ObjectRef(None, "reporting", "vSales")
    ]


def test_three_part_name_carries_catalog():
    assert referenced_objects("SELECT * FROM Finance.reporting.vSales") == [
        ObjectRef("Finance", "reporting", "vSales")
    ]


def test_multiple_tables_in_a_join():
    refs = referenced_objects(
        "SELECT a.* FROM dbo.Orders o JOIN ref.Currency c ON o.cur = c.id"
    )
    assert ObjectRef(None, "dbo", "Orders") in refs
    assert ObjectRef(None, "ref", "Currency") in refs


def test_cte_names_are_not_treated_as_objects():
    refs = referenced_objects(
        "WITH x AS (SELECT 1 AS n) SELECT * FROM x JOIN reporting.Sales s ON s.n = x.n"
    )
    assert ObjectRef(None, "reporting", "Sales") in refs
    assert all(r.name.lower() != "x" for r in refs)


def test_constant_select_has_no_object_refs():
    assert referenced_objects("SELECT 1") == []


def test_table_valued_function_carries_its_name():
    # A TVF is reached like a table; access control must see its real name, not "".
    assert referenced_objects("SELECT * FROM secret.fn_dump_payroll()") == [
        ObjectRef(None, "secret", "fn_dump_payroll")
    ]


def test_schema_qualified_scalar_function_is_captured():
    # A scalar UDF can read whatever the session can read, so it is an object
    # reference subject to access control.
    assert referenced_objects("SELECT secret.fn_get_ssn(42)") == [
        ObjectRef(None, "secret", "fn_get_ssn")
    ]


def test_three_part_scalar_function_carries_catalog():
    assert referenced_objects("SELECT payroll.secret.fn_get_ssn(42)") == [
        ObjectRef("payroll", "secret", "fn_get_ssn")
    ]


def test_unqualified_builtin_functions_are_not_objects():
    # Built-ins (GETDATE, COUNT) are unqualified and must not be treated as objects.
    assert referenced_objects("SELECT GETDATE()") == []
    refs = referenced_objects("SELECT COUNT(*) FROM dbo.Orders")
    assert refs == [ObjectRef(None, "dbo", "Orders")]


def test_scalar_function_in_allowed_position_alongside_table():
    refs = referenced_objects("SELECT dbo.fn_format(o.x) FROM dbo.Orders o")
    assert ObjectRef(None, "dbo", "Orders") in refs
    assert ObjectRef(None, "dbo", "fn_format") in refs
