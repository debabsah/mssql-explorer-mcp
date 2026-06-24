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

import json
from datetime import datetime, timezone

from mssql_explorer_mcp.audit import AuditWriter


class _Clock:
    """Returns each given stamp once, then sticks on the last (so a writer can be
    reused across calls without exhausting the clock)."""

    def __init__(self, *stamps):
        self._stamps = list(stamps)

    def __call__(self):
        return self._stamps.pop(0) if len(self._stamps) > 1 else self._stamps[0]


def test_record_routes_to_date_and_identity_file(tmp_path):
    stamp = datetime(2026, 6, 15, 9, 2, 12, tzinfo=timezone.utc)
    AuditWriter(tmp_path, now=_Clock(stamp)).record(
        tool="list_instances", arguments={}, identity="mcpsvc", outcome="ok", duration_ms=1.0
    )

    path = tmp_path / "2026-06-15" / "mcpsvc.jsonl"
    assert path.exists()
    rec = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
    assert rec["tool"] == "list_instances"
    assert rec["identity"] == "mcpsvc"
    assert rec["timestamp"] == "2026-06-15T09:02:12+00:00"


def test_unsafe_identity_is_sanitized_in_filename_only(tmp_path):
    stamp = datetime(2026, 6, 15, tzinfo=timezone.utc)
    AuditWriter(tmp_path, now=_Clock(stamp)).record(
        tool="list_instances", arguments={}, identity="<unresolved>", outcome="ok", duration_ms=1.0
    )

    path = tmp_path / "2026-06-15" / "_unresolved_.jsonl"
    assert path.exists()
    rec = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
    assert rec["identity"] == "<unresolved>"  # raw identity preserved in the body


def test_records_across_midnight_utc_split_into_adjacent_day_folders(tmp_path):
    writer = AuditWriter(
        tmp_path,
        now=_Clock(
            datetime(2026, 6, 15, 23, 59, tzinfo=timezone.utc),
            datetime(2026, 6, 16, 0, 1, tzinfo=timezone.utc),
        ),
    )
    writer.record(tool="t", arguments={}, identity="mcpsvc", outcome="ok", duration_ms=1.0)
    writer.record(tool="t", arguments={}, identity="mcpsvc", outcome="ok", duration_ms=1.0)

    assert (tmp_path / "2026-06-15" / "mcpsvc.jsonl").exists()
    assert (tmp_path / "2026-06-16" / "mcpsvc.jsonl").exists()


def test_same_day_same_identity_appends_to_one_file(tmp_path):
    writer = AuditWriter(tmp_path, now=_Clock(datetime(2026, 6, 15, 1, tzinfo=timezone.utc)))
    writer.record(tool="a", arguments={}, identity="mcpsvc", outcome="ok", duration_ms=1.0)
    writer.record(tool="b", arguments={}, identity="mcpsvc", outcome="ok", duration_ms=1.0)

    lines = (tmp_path / "2026-06-15" / "mcpsvc.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["tool"] == "a"
    assert json.loads(lines[1])["tool"] == "b"


def test_default_clock_is_utc_now(tmp_path):
    # No injected clock: a record still routes to today's UTC folder and parses.
    AuditWriter(tmp_path).record(
        tool="list_instances", arguments={}, identity="mcpsvc", outcome="ok", duration_ms=1.0
    )
    [path] = list(tmp_path.rglob("mcpsvc.jsonl"))
    rec = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
    assert datetime.fromisoformat(rec["timestamp"]).tzinfo is not None


def test_audit_never_records_result_rows(tmp_path):
    AuditWriter(tmp_path, now=_Clock(datetime(2026, 6, 15, tzinfo=timezone.utc))).record(
        tool="run_query", arguments={"sql": "SELECT 1"}, identity="svc_reporting", outcome="ok", duration_ms=1.0
    )

    path = tmp_path / "2026-06-15" / "svc_reporting.jsonl"
    rec = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
    assert set(rec.keys()) == {"timestamp", "tool", "arguments", "identity", "outcome", "duration_ms"}
    for forbidden in ("rows", "result", "results", "data", "row", "values"):
        assert forbidden not in rec


def test_audit_includes_target_when_given(tmp_path):
    AuditWriter(tmp_path, now=_Clock(datetime(2026, 6, 15, tzinfo=timezone.utc))).record(
        tool="list_databases",
        arguments={"instance": "PRD-FIN"},
        identity="svc_reporting",
        outcome="ok",
        duration_ms=1.0,
        target={"instance": "PRD-FIN", "database": None},
    )

    path = tmp_path / "2026-06-15" / "svc_reporting.jsonl"
    rec = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
    assert rec["target"] == {"instance": "PRD-FIN", "database": None}


def test_audit_omits_target_when_not_given(tmp_path):
    AuditWriter(tmp_path, now=_Clock(datetime(2026, 6, 15, tzinfo=timezone.utc))).record(
        tool="list_instances", arguments={}, identity="mcpsvc", outcome="ok", duration_ms=1.0
    )

    path = tmp_path / "2026-06-15" / "mcpsvc.jsonl"
    rec = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
    assert "target" not in rec
    assert rec["duration_ms"] == 1.0


def test_empty_or_all_unsafe_identity_falls_back_to_unknown(tmp_path):
    AuditWriter(tmp_path, now=_Clock(datetime(2026, 6, 15, tzinfo=timezone.utc))).record(
        tool="list_instances", arguments={}, identity="", outcome="ok", duration_ms=1.0
    )
    path = tmp_path / "2026-06-15" / "unknown.jsonl"
    assert path.exists()
    rec = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
    assert rec["identity"] == ""  # raw identity (even empty) preserved in the body


def test_audit_includes_row_count_when_given(tmp_path):
    AuditWriter(tmp_path, now=_Clock(datetime(2026, 6, 15, tzinfo=timezone.utc))).record(
        tool="run_query",
        arguments={"sql": "SELECT 1"},
        identity="mcpsvc",
        outcome="ok",
        duration_ms=1.0,
        row_count=42,
    )
    path = tmp_path / "2026-06-15" / "mcpsvc.jsonl"
    rec = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
    assert rec["row_count"] == 42
