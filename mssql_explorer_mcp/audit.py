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

"""Append-only JSONL audit log, partitioned by date and identity.

One record per tool call: query and metadata only, never result rows. The record
shape is keyword-only by construction so result data cannot be passed in by
accident. Records are written under a base directory as
`<base>/<YYYY-MM-DD>/<identity>.jsonl`: one folder per UTC day, one file per
identity, so a reviewer can find a day's activity and tell accounts apart. This
revises ADR 0004's single-shared-file placement (see ADR 0006); the record shape
is unchanged.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

# Session identity is resolved by the connection provider; until a session is
# resolved the audit log records this placeholder.
UNRESOLVED_IDENTITY = "<unresolved>"

_UNSAFE_FILENAME = re.compile(r"[^A-Za-z0-9._-]")


def _safe_filename(identity: str) -> str:
    """Map an identity to a filename-safe stem (e.g. "<unresolved>" -> "_unresolved_").

    Falls back to "unknown" if sanitizing leaves nothing, so the audit record
    always has a writable path even for a degenerate identity.
    """
    safe = _UNSAFE_FILENAME.sub("_", identity)
    return safe or "unknown"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class AuditWriter:
    def __init__(self, base_dir: str | Path, now: Callable[[], datetime] = _utc_now):
        self.base_dir = Path(base_dir)
        self._now = now

    def record(
        self,
        *,
        tool: str,
        arguments: dict,
        identity: str,
        outcome: str,
        duration_ms: float,
        target: dict | None = None,
        row_count: int | None = None,
    ) -> dict:
        """Append one audit record and return it.

        The destination file is `<base>/<UTC date>/<sanitized identity>.jsonl`,
        computed from the same instant stored in `timestamp`, so a long-running
        process rolls into the next day's folder on its own. `target` and
        `row_count` are included only when provided; result rows are never
        accepted by this API.
        """
        stamp = self._now()
        rec = {
            "timestamp": stamp.isoformat(),
            "tool": tool,
            "arguments": arguments,
            "identity": identity,
            "outcome": outcome,
            "duration_ms": round(float(duration_ms), 3),
        }
        if target is not None:
            rec["target"] = target
        if row_count is not None:
            rec["row_count"] = row_count

        path = self.base_dir / stamp.strftime("%Y-%m-%d") / f"{_safe_filename(identity)}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
        return rec
