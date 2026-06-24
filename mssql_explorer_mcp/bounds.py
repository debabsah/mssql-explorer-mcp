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

"""Query bounding: a row cap and a timeout applied to every executed query.

Per-query overrides are clamped to hard maxima so a caller can raise the ceiling
for heavy profiling but never remove the safety limit. Execution itself (applying
these to a live cursor) lands with the query runner in a later slice.
"""

from __future__ import annotations

from dataclasses import dataclass

DEFAULT_ROW_CAP = 1_000
MAX_ROW_CAP = 50_000
DEFAULT_TIMEOUT_S = 30
MAX_TIMEOUT_S = 120


def clamp_row_cap(requested: int | None) -> int:
    """Resolve the effective row cap, clamped to the hard maximum."""
    if requested is None:
        return DEFAULT_ROW_CAP
    if requested <= 0:
        raise ValueError("row cap must be a positive integer")
    return min(requested, MAX_ROW_CAP)


def clamp_timeout(requested: int | None) -> int:
    """Resolve the effective query timeout (seconds), clamped to the hard maximum."""
    if requested is None:
        return DEFAULT_TIMEOUT_S
    if requested <= 0:
        raise ValueError("timeout must be a positive integer (seconds)")
    return min(requested, MAX_TIMEOUT_S)


@dataclass(frozen=True)
class QueryBounds:
    row_cap: int
    timeout_s: int


def resolve_bounds(
    row_cap: int | None = None, timeout_s: int | None = None
) -> QueryBounds:
    """Resolve and clamp both bounds for a query."""
    return QueryBounds(
        row_cap=clamp_row_cap(row_cap), timeout_s=clamp_timeout(timeout_s)
    )
