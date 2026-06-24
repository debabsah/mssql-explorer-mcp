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

from mssql_explorer_mcp.access import NOT_REACHABLE, AccessResolver
from mssql_explorer_mcp.registry import Database, Instance
from mssql_explorer_mcp.sqlrefs import ObjectRef


@pytest.fixture
def resolver() -> AccessResolver:
    return AccessResolver(
        [
            Instance(
                label="PRD-FIN",
                host="sql-finance.example.local",
                realm="integrated",
                databases=[
                    Database(
                        name="Finance",
                        allow_schemas=["reporting", "ref"],
                        deny_objects=["reporting.vEmployeeSSN"],
                    )
                ],
            ),
            Instance(
                label="PRD-ETL",
                host="sql-etl.example.local",
                realm="svc_reporting",
                databases=[Database(name="Staging", allow_schemas=["stg"])],
            ),
        ]
    )


# --- realm filtering ---------------------------------------------------------

def test_visible_instances_filters_by_realm(resolver):
    assert [i.label for i in resolver.visible_instances("integrated")] == ["PRD-FIN"]
    assert [i.label for i in resolver.visible_instances("svc_reporting")] == ["PRD-ETL"]


def test_visible_instances_unknown_realm_sees_nothing(resolver):
    assert resolver.visible_instances("nobody") == []


# --- database reachability (deny-by-default + system hiding + realm) ----------

def test_allowed_database_is_reachable(resolver):
    assert resolver.is_database_allowed("integrated", "PRD-FIN", "Finance").allowed is True


def test_database_name_match_is_case_insensitive(resolver):
    assert resolver.is_database_allowed("integrated", "PRD-FIN", "finance").allowed is True


def test_unlisted_database_is_denied_by_default(resolver):
    assert resolver.is_database_allowed("integrated", "PRD-FIN", "HR").allowed is False


@pytest.mark.parametrize("system_db", ["master", "model", "msdb", "tempdb", "TempDB"])
def test_system_databases_are_hidden(resolver, system_db):
    assert resolver.is_database_allowed("integrated", "PRD-FIN", system_db).allowed is False


def test_instance_in_other_realm_is_not_reachable(resolver):
    # PRD-ETL belongs to svc_reporting, not integrated
    assert resolver.is_database_allowed("integrated", "PRD-ETL", "Staging").allowed is False
    assert resolver.is_database_allowed("svc_reporting", "PRD-ETL", "Staging").allowed is True


def test_unknown_instance_is_denied(resolver):
    assert resolver.is_database_allowed("integrated", "NOPE", "Finance").allowed is False


# --- object access (schema-allow + object-deny carve-outs) --------------------

def test_object_in_allowed_schema_is_allowed(resolver):
    assert resolver.is_object_allowed("integrated", "PRD-FIN", "Finance", "reporting", "vSales").allowed is True
    assert resolver.is_object_allowed("integrated", "PRD-FIN", "Finance", "ref", "Currency").allowed is True


def test_object_deny_carveout(resolver):
    assert resolver.is_object_allowed("integrated", "PRD-FIN", "Finance", "reporting", "vEmployeeSSN").allowed is False


def test_object_deny_carveout_is_case_insensitive(resolver):
    assert resolver.is_object_allowed("integrated", "PRD-FIN", "Finance", "REPORTING", "VEMPLOYEESSN").allowed is False


def test_object_in_disallowed_schema_is_denied(resolver):
    assert resolver.is_object_allowed("integrated", "PRD-FIN", "Finance", "hr", "People").allowed is False


def test_object_in_unlisted_database_is_denied(resolver):
    assert resolver.is_object_allowed("integrated", "PRD-FIN", "HR", "reporting", "x").allowed is False


# --- non-leaking refusals ----------------------------------------------------

def test_all_refusals_use_the_uniform_non_leaking_message(resolver):
    refusals = [
        resolver.is_database_allowed("integrated", "PRD-FIN", "HR"),
        resolver.is_database_allowed("integrated", "PRD-FIN", "master"),
        resolver.is_database_allowed("integrated", "PRD-ETL", "Staging"),
        resolver.is_object_allowed("integrated", "PRD-FIN", "Finance", "reporting", "vEmployeeSSN"),
        resolver.is_object_allowed("integrated", "PRD-FIN", "Finance", "hr", "People"),
    ]
    for decision in refusals:
        assert decision.allowed is False
        assert decision.reason == NOT_REACHABLE


def test_refusal_never_leaks_the_denied_object_name(resolver):
    decision = resolver.is_object_allowed(
        "integrated", "PRD-FIN", "Finance", "reporting", "vEmployeeSSN"
    )
    assert "employeessn" not in decision.reason.lower()


def test_allow_decisions_have_no_reason(resolver):
    assert resolver.is_database_allowed("integrated", "PRD-FIN", "Finance").reason is None
    assert resolver.is_object_allowed("integrated", "PRD-FIN", "Finance", "ref", "Currency").reason is None


# --- authorize_query (whole-query enforcement over referenced objects) --------

def test_authorize_query_allows_allowed_objects(resolver):
    refs = [ObjectRef(None, "reporting", "vSales"), ObjectRef(None, "ref", "Currency")]
    assert resolver.authorize_query("integrated", "PRD-FIN", "Finance", refs).allowed is True


def test_authorize_query_denies_if_any_object_denied(resolver):
    refs = [ObjectRef(None, "reporting", "vSales"), ObjectRef(None, "reporting", "vEmployeeSSN")]
    decision = resolver.authorize_query("integrated", "PRD-FIN", "Finance", refs)
    assert decision.allowed is False
    assert decision.reason == NOT_REACHABLE


def test_authorize_query_denies_unlisted_schema(resolver):
    assert (
        resolver.authorize_query(
            "integrated", "PRD-FIN", "Finance", [ObjectRef(None, "hr", "People")]
        ).allowed
        is False
    )


def test_authorize_query_unqualified_defaults_to_dbo_and_is_denied(resolver):
    # dbo is not in allow_schemas (reporting, ref), so an unqualified table is denied.
    assert (
        resolver.authorize_query(
            "integrated", "PRD-FIN", "Finance", [ObjectRef(None, None, "SomeTable")]
        ).allowed
        is False
    )


def test_authorize_query_denies_when_no_database_context(resolver):
    assert (
        resolver.authorize_query(
            "integrated", "PRD-FIN", None, [ObjectRef(None, "reporting", "vSales")]
        ).allowed
        is False
    )


def test_authorize_query_uses_three_part_catalog(resolver):
    # A 3-part name targeting an unlisted database is denied even if the schema matches.
    assert (
        resolver.authorize_query(
            "integrated", "PRD-FIN", "Finance", [ObjectRef("Other", "reporting", "vSales")]
        ).allowed
        is False
    )


def test_authorize_query_with_no_refs_is_allowed(resolver):
    assert resolver.authorize_query("integrated", "PRD-FIN", "Finance", []).allowed is True


def test_authorize_query_denies_function_in_denied_schema(resolver):
    # A scalar UDF in a non-allowed schema must be denied, not tunnelled through.
    refs = [ObjectRef(None, "secret", "fn_get_ssn")]
    assert resolver.authorize_query("integrated", "PRD-FIN", "Finance", refs).allowed is False


def test_authorize_query_allows_function_in_allowed_schema(resolver):
    refs = [ObjectRef(None, "reporting", "fn_label")]
    assert resolver.authorize_query("integrated", "PRD-FIN", "Finance", refs).allowed is True


def test_authorize_query_fails_closed_on_empty_object_name(resolver):
    # A ref we could not fully resolve (empty name) must deny, never silently pass.
    refs = [ObjectRef(None, "reporting", "")]
    assert resolver.authorize_query("integrated", "PRD-FIN", "Finance", refs).allowed is False
