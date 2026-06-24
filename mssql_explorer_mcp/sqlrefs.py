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

"""Extract the table/view objects a query references, for access enforcement.

CTE names appear as table references in the parse tree but are not real objects,
so they are excluded. The gate (gate.py) has already guaranteed the SQL is a
single parseable read query before this runs.
"""

from __future__ import annotations

from dataclasses import dataclass

import sqlglot
from sqlglot import exp


@dataclass(frozen=True)
class ObjectRef:
    catalog: str | None
    schema: str | None
    name: str


def _qualifier_names(node: exp.Expression) -> list[str]:
    """Flatten a dotted qualifier (e.g. catalog.schema) into its identifier names."""
    if isinstance(node, exp.Identifier):
        return [node.name]
    if isinstance(node, exp.Dot):
        return _qualifier_names(node.this) + _qualifier_names(node.expression)
    return []


def referenced_objects(sql: str) -> list[ObjectRef]:
    try:
        tree = sqlglot.parse_one(sql, dialect="tsql")
    except Exception:
        return []
    if tree is None:
        return []

    cte_names = {cte.alias.lower() for cte in tree.find_all(exp.CTE) if cte.alias}

    refs: list[ObjectRef] = []
    for table in tree.find_all(exp.Table):
        catalog = table.catalog or None
        schema = table.db or None
        name = table.name
        # A table-valued function (e.g. FROM secret.fn()) parses as a Table whose
        # `this` is the function call; its name lives there, not in table.name.
        if not name and isinstance(table.this, exp.Anonymous):
            name = str(table.this.this)
        if catalog is None and schema is None and name.lower() in cte_names:
            continue  # a reference to a CTE, not a real object
        refs.append(ObjectRef(catalog=catalog, schema=schema, name=name))

    # A schema-qualified scalar function (e.g. secret.fn_get_ssn(...)) parses as a
    # Dot whose right-hand side is the function call. It can read whatever the
    # session can read, so it is an object reference subject to access control.
    # An unqualified function (a built-in such as GETDATE/COUNT) has no Dot and is
    # not captured.
    for dot in tree.find_all(exp.Dot):
        if not isinstance(dot.expression, exp.Anonymous):
            continue
        names = _qualifier_names(dot.this)
        func_name = str(dot.expression.this)
        if len(names) >= 2:
            catalog, schema = names[-2], names[-1]
        elif len(names) == 1:
            catalog, schema = None, names[0]
        else:
            catalog, schema = None, None
        refs.append(ObjectRef(catalog=catalog, schema=schema, name=func_name))

    return refs
