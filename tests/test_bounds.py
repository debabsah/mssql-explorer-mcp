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

from mssql_explorer_mcp.bounds import (
    DEFAULT_ROW_CAP,
    DEFAULT_TIMEOUT_S,
    MAX_ROW_CAP,
    MAX_TIMEOUT_S,
    clamp_row_cap,
    clamp_timeout,
    resolve_bounds,
)


def test_row_cap_defaults_when_unspecified():
    assert clamp_row_cap(None) == DEFAULT_ROW_CAP == 1000


def test_row_cap_passes_through_within_range():
    assert clamp_row_cap(500) == 500
    assert clamp_row_cap(1) == 1


def test_row_cap_clamps_to_hard_max():
    assert clamp_row_cap(999_999) == MAX_ROW_CAP == 50_000
    assert clamp_row_cap(50_000) == 50_000


@pytest.mark.parametrize("bad", [0, -1, -1000])
def test_row_cap_rejects_non_positive(bad):
    with pytest.raises(ValueError):
        clamp_row_cap(bad)


def test_timeout_defaults_when_unspecified():
    assert clamp_timeout(None) == DEFAULT_TIMEOUT_S == 30


def test_timeout_passes_through_within_range():
    assert clamp_timeout(10) == 10
    assert clamp_timeout(1) == 1


def test_timeout_clamps_to_hard_max():
    assert clamp_timeout(10_000) == MAX_TIMEOUT_S == 120
    assert clamp_timeout(120) == 120


@pytest.mark.parametrize("bad", [0, -1, -30])
def test_timeout_rejects_non_positive(bad):
    with pytest.raises(ValueError):
        clamp_timeout(bad)


def test_resolve_bounds_applies_both_defaults():
    bounds = resolve_bounds()
    assert bounds.row_cap == 1000
    assert bounds.timeout_s == 30


def test_resolve_bounds_clamps_both_overrides():
    bounds = resolve_bounds(row_cap=10_000_000, timeout_s=10_000)
    assert bounds.row_cap == 50_000
    assert bounds.timeout_s == 120
