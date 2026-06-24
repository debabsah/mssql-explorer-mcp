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

"""Database discovery on a live connection.

System Databases (master/model/msdb/tempdb, the four with database_id <= 4) are
hidden by default so exploration is not cluttered.
"""

from __future__ import annotations


def list_databases(conn) -> list[str]:
    """Return user Database names on the connected Instance, system DBs hidden."""
    cur = conn.cursor()
    cur.execute("SELECT name FROM sys.databases WHERE database_id > 4 ORDER BY name")
    return [row[0] for row in cur.fetchall()]
