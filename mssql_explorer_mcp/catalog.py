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

"""System-catalog and DMV reads: query tuning, SQL Agent jobs, SSIS catalog.

All read-only. DMV tools require VIEW SERVER STATE / VIEW DATABASE STATE; the
SSIS catalog requires an SSISDB on the Instance. When the required permission or
catalog is missing, each function degrades to ``{"available": False, "note": ...}``
rather than surfacing a raw driver error.
"""

from __future__ import annotations


def _degraded(exc: Exception) -> dict:
    return {"available": False, "note": str(exc).strip()}


def find_slow_queries(conn, top: int = 20) -> dict:
    """Top cached queries by total elapsed time (sys.dm_exec_query_stats)."""
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT TOP (?) "
            "SUBSTRING(t.text, (qs.statement_start_offset/2)+1, "
            "  ((CASE qs.statement_end_offset WHEN -1 THEN DATALENGTH(t.text) "
            "    ELSE qs.statement_end_offset END - qs.statement_start_offset)/2)+1), "
            "qs.execution_count, "
            "qs.total_elapsed_time/1000.0, "
            "(qs.total_elapsed_time/qs.execution_count)/1000.0, "
            "qs.total_worker_time/1000.0 "
            "FROM sys.dm_exec_query_stats qs "
            "CROSS APPLY sys.dm_exec_sql_text(qs.sql_handle) t "
            "ORDER BY qs.total_elapsed_time DESC",
            top,
        )
        queries = [
            {
                "query_text": text,
                "execution_count": execs,
                "total_elapsed_ms": float(total_ms),
                "avg_elapsed_ms": float(avg_ms),
                "total_cpu_ms": float(cpu_ms),
            }
            for text, execs, total_ms, avg_ms, cpu_ms in cur.fetchall()
        ]
        return {"available": True, "queries": queries}
    except Exception as exc:  # missing VIEW SERVER STATE
        return _degraded(exc)


def index_health(conn, top: int = 50) -> dict:
    """Index usage and missing-index suggestions for the current Database."""
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT TOP (?) OBJECT_SCHEMA_NAME(s.object_id), OBJECT_NAME(s.object_id), "
            "i.name, s.user_seeks, s.user_scans, s.user_lookups, s.user_updates "
            "FROM sys.dm_db_index_usage_stats s "
            "JOIN sys.indexes i ON i.object_id = s.object_id AND i.index_id = s.index_id "
            "WHERE s.database_id = DB_ID() "
            "ORDER BY (s.user_seeks + s.user_scans + s.user_lookups) DESC",
            top,
        )
        usage = [
            {
                "schema": sch,
                "table": tbl,
                "index": idx,
                "seeks": seeks,
                "scans": scans,
                "lookups": lookups,
                "updates": updates,
            }
            for sch, tbl, idx, seeks, scans, lookups, updates in cur.fetchall()
        ]
        cur.execute(
            "SELECT TOP (?) OBJECT_NAME(d.object_id), d.equality_columns, "
            "d.inequality_columns, d.included_columns, gs.avg_user_impact "
            "FROM sys.dm_db_missing_index_details d "
            "JOIN sys.dm_db_missing_index_groups g ON g.index_handle = d.index_handle "
            "JOIN sys.dm_db_missing_index_group_stats gs "
            "  ON gs.group_handle = g.index_group_handle "
            "WHERE d.database_id = DB_ID() "
            "ORDER BY gs.avg_user_impact DESC",
            top,
        )
        missing = [
            {
                "table": tbl,
                "equality_columns": eq,
                "inequality_columns": ineq,
                "included_columns": incl,
                "avg_user_impact": float(impact) if impact is not None else None,
            }
            for tbl, eq, ineq, incl, impact in cur.fetchall()
        ]
        return {"available": True, "index_usage": usage, "missing_indexes": missing}
    except Exception as exc:
        return _degraded(exc)


def list_jobs(conn) -> dict:
    """SQL Agent jobs and their schedules from msdb."""
    cur = conn.cursor()
    try:
        cur.execute("SELECT job_id, name, enabled FROM msdb.dbo.sysjobs ORDER BY name")
        jobs = {
            str(job_id): {"name": name, "enabled": bool(enabled), "schedules": []}
            for job_id, name, enabled in cur.fetchall()
        }
        cur.execute(
            "SELECT js.job_id, s.name, s.enabled "
            "FROM msdb.dbo.sysjobschedules js "
            "JOIN msdb.dbo.sysschedules s ON s.schedule_id = js.schedule_id"
        )
        for job_id, sched_name, sched_enabled in cur.fetchall():
            job = jobs.get(str(job_id))
            if job is not None:
                job["schedules"].append(
                    {"name": sched_name, "enabled": bool(sched_enabled)}
                )
        return {"available": True, "jobs": list(jobs.values())}
    except Exception as exc:
        return _degraded(exc)


def _ssisdb_present(cur) -> bool:
    cur.execute("SELECT DB_ID('SSISDB')")
    return cur.fetchone()[0] is not None


def list_ssis_packages(conn) -> dict:
    """SSIS catalog projects/packages with parameters and environment variables."""
    cur = conn.cursor()
    try:
        if not _ssisdb_present(cur):
            return {
                "available": False,
                "note": "SSIS catalog (SSISDB) is not present on this Instance",
            }
        cur.execute(
            "SELECT p.name, prj.name "
            "FROM SSISDB.catalog.packages p "
            "JOIN SSISDB.catalog.projects prj ON prj.project_id = p.project_id "
            "ORDER BY prj.name, p.name"
        )
        packages = [
            {"package": pkg, "project": prj} for pkg, prj in cur.fetchall()
        ]
        return {"available": True, "packages": packages}
    except Exception as exc:
        return _degraded(exc)


def list_ssis_executions(conn, top: int = 50) -> dict:
    """SSIS package execution history from the catalog."""
    cur = conn.cursor()
    try:
        if not _ssisdb_present(cur):
            return {
                "available": False,
                "note": "SSIS catalog (SSISDB) is not present on this Instance",
            }
        cur.execute(
            "SELECT TOP (?) execution_id, folder_name, project_name, package_name, "
            "status, start_time "
            "FROM SSISDB.catalog.executions ORDER BY start_time DESC",
            top,
        )
        executions = [
            {
                "execution_id": ex_id,
                "folder": folder,
                "project": project,
                "package": package,
                "status": status,
                "start_time": start.isoformat() if start is not None else None,
            }
            for ex_id, folder, project, package, status, start in cur.fetchall()
        ]
        return {"available": True, "executions": executions}
    except Exception as exc:
        return _degraded(exc)
