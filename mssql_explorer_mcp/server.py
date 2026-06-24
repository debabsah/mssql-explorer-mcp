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

"""The MCP server (stdio transport).

The tool layer is thin: it composes the registry, the discovery projections, the
identity/connection/secret providers, and the audit writer. A session runs as one
resolved identity; every call is audited under that identity (ADR 0001, 0004).
"""

from __future__ import annotations

import getpass
import os
import time
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from mssql_explorer_mcp import catalog, discovery, explain, introspect, profile
from mssql_explorer_mcp.access import NOT_REACHABLE, AccessResolver
from mssql_explorer_mcp.audit import AuditWriter
from mssql_explorer_mcp.bounds import resolve_bounds
from mssql_explorer_mcp.connection import connect
from mssql_explorer_mcp.databases import list_databases as db_list_databases
from mssql_explorer_mcp.gate import check_query
from mssql_explorer_mcp.identity import SessionIdentity, resolve_session_identity
from mssql_explorer_mcp.query import execute_read_query
from mssql_explorer_mcp.registry import load_registry
from mssql_explorer_mcp.secrets import KeyringSecretProvider, SecretProvider
from mssql_explorer_mcp.session import SessionState
from mssql_explorer_mcp.sqlrefs import referenced_objects

DEFAULT_REGISTRY = "instances.yaml"
DEFAULT_AUDIT_DIR = "audit_log"


def _ms(start: float) -> float:
    return (time.perf_counter() - start) * 1000


def create_server(
    *,
    registry_path: str | Path,
    audit_dir: str | Path,
    identity: SessionIdentity,
    secret_provider: SecretProvider,
    connect_fn=connect,
) -> FastMCP:
    """Build the MCP server bound to a registry, audit directory, and session identity."""
    instances = load_registry(registry_path)
    instances_by_label = {inst.label: inst for inst in instances}
    resolver = AccessResolver(instances)
    audit = AuditWriter(audit_dir)
    session = SessionState()
    mcp = FastMCP("mssql-explorer-mcp")

    # Access control keys off identity.realm; the audit records the accountable
    # principal (the real privileged OS account, e.g. mcpsvc), falling back to the
    # realm only if no principal was resolved. See ADR 0005.
    audit_identity = identity.principal or identity.realm

    def reachable_instance(label):
        """The Instance for `label` if it is reachable in this session's realm."""
        inst = instances_by_label.get(label) if label else None
        if inst is not None and inst.realm == identity.realm:
            return inst
        return None

    def _audit(tool, arguments, target, outcome, start, **extra):
        audit.record(
            tool=tool,
            arguments=arguments,
            identity=audit_identity,
            outcome=outcome,
            duration_ms=_ms(start),
            target=target,
            **extra,
        )

    @mcp.tool()
    def list_instances() -> list[dict]:
        """List the SQL Server Instances reachable in this session (label, DNS alias, realm)."""
        start = time.perf_counter()
        rows = discovery.list_instances(resolver.visible_instances(identity.realm))
        audit.record(
            tool="list_instances",
            arguments={},
            identity=audit_identity,
            outcome="ok",
            duration_ms=_ms(start),
        )
        return rows

    @mcp.tool()
    def set_default_target(
        instance: str | None = None, database: str | None = None
    ) -> dict:
        """Set the session default target Instance/Database used when a call omits them."""
        start = time.perf_counter()
        session.set_default_target(instance=instance, database=database)
        result = {
            "default_instance": session.default_instance,
            "default_database": session.default_database,
        }
        audit.record(
            tool="set_default_target",
            arguments={"instance": instance, "database": database},
            identity=audit_identity,
            outcome="ok",
            duration_ms=_ms(start),
        )
        return result

    @mcp.tool()
    def list_databases(instance: str | None = None) -> list[str]:
        """List user Databases on an Instance (system Databases hidden, allow rules applied)."""
        start = time.perf_counter()
        target_instance = session.resolve_instance(instance)
        target = {"instance": target_instance, "database": None}
        if target_instance is None:
            audit.record(
                tool="list_databases",
                arguments={"instance": instance},
                identity=audit_identity,
                outcome="error",
                duration_ms=_ms(start),
                target=target,
            )
            raise ValueError(
                "no target Instance; pass instance= or set one with set_default_target"
            )
        inst = reachable_instance(target_instance)
        if inst is None:
            audit.record(
                tool="list_databases",
                arguments={"instance": instance},
                identity=audit_identity,
                outcome="refused",
                duration_ms=_ms(start),
                target=target,
            )
            raise ValueError(NOT_REACHABLE)
        conn = connect_fn(
            identity=identity, host=inst.host, secret_provider=secret_provider
        )
        try:
            names = db_list_databases(conn)
        finally:
            conn.close()
        allowed = [
            name
            for name in names
            if resolver.is_database_allowed(identity.realm, target_instance, name).allowed
        ]
        audit.record(
            tool="list_databases",
            arguments={"instance": target_instance},
            identity=audit_identity,
            outcome="ok",
            duration_ms=_ms(start),
            target=target,
        )
        return allowed

    @mcp.tool()
    def run_query(
        sql: str,
        instance: str | None = None,
        database: str | None = None,
        max_rows: int | None = None,
        timeout: int | None = None,
    ) -> dict:
        """Run a single read-only query and return structured rows (gated, bounded)."""
        start = time.perf_counter()
        target_instance = session.resolve_instance(instance)
        target_database = session.resolve_database(database)
        target = {"instance": target_instance, "database": target_database}

        decision = check_query(sql)
        if not decision.allowed:
            audit.record(
                tool="run_query",
                arguments={"sql": sql},
                identity=audit_identity,
                outcome="rejected",
                duration_ms=_ms(start),
                target=target,
            )
            raise ValueError(f"query rejected by the read-only gate: {decision.reason}")

        refs = referenced_objects(sql)
        if not resolver.authorize_query(
            identity.realm, target_instance, target_database, refs
        ).allowed:
            audit.record(
                tool="run_query",
                arguments={"sql": sql},
                identity=audit_identity,
                outcome="refused",
                duration_ms=_ms(start),
                target=target,
            )
            raise ValueError(NOT_REACHABLE)

        bounds = resolve_bounds(row_cap=max_rows, timeout_s=timeout)
        if target_instance is None:
            audit.record(
                tool="run_query",
                arguments={"sql": sql},
                identity=audit_identity,
                outcome="error",
                duration_ms=_ms(start),
                target=target,
            )
            raise ValueError(
                "no target Instance; pass instance= or set one with set_default_target"
            )
        inst = reachable_instance(target_instance)
        if inst is None:
            audit.record(
                tool="run_query",
                arguments={"sql": sql},
                identity=audit_identity,
                outcome="refused",
                duration_ms=_ms(start),
                target=target,
            )
            raise ValueError(NOT_REACHABLE)

        conn = connect_fn(
            identity=identity,
            host=inst.host,
            secret_provider=secret_provider,
            database=target_database,
        )
        try:
            result = execute_read_query(conn, sql, bounds.row_cap, bounds.timeout_s)
        finally:
            conn.close()

        audit.record(
            tool="run_query",
            arguments={"sql": sql},
            identity=audit_identity,
            outcome="ok",
            duration_ms=_ms(start),
            target=target,
            row_count=result.row_count,
        )
        return {
            "columns": result.columns,
            "rows": result.rows,
            "row_count": result.row_count,
            "truncated": result.truncated,
        }

    @mcp.tool()
    def list_tables(
        instance: str | None = None,
        database: str | None = None,
        schema: str | None = None,
    ) -> list[dict]:
        """List tables and views in an allowed Database/schema (denied objects excluded)."""
        start = time.perf_counter()
        ti = session.resolve_instance(instance)
        td = session.resolve_database(database)
        target = {"instance": ti, "database": td}
        args = {"instance": ti, "database": td, "schema": schema}
        if ti is None or td is None:
            _audit("list_tables", args, target, "error", start)
            raise ValueError("target Instance and Database are required")
        inst = reachable_instance(ti)
        if inst is None or not resolver.is_database_allowed(identity.realm, ti, td).allowed:
            _audit("list_tables", args, target, "refused", start)
            raise ValueError(NOT_REACHABLE)
        conn = connect_fn(
            identity=identity, host=inst.host, secret_provider=secret_provider, database=td
        )
        try:
            tables = introspect.list_tables(conn, schema)
        finally:
            conn.close()
        allowed = [
            t
            for t in tables
            if resolver.is_object_allowed(
                identity.realm, ti, td, t["schema"], t["name"]
            ).allowed
        ]
        _audit("list_tables", args, target, "ok", start)
        return allowed

    @mcp.tool()
    def describe_table(
        table: str,
        schema: str = "dbo",
        instance: str | None = None,
        database: str | None = None,
    ) -> dict:
        """Describe a table/view: columns, primary/foreign keys, and indexes."""
        start = time.perf_counter()
        ti = session.resolve_instance(instance)
        td = session.resolve_database(database)
        target = {"instance": ti, "database": td}
        args = {"instance": ti, "database": td, "schema": schema, "table": table}
        if ti is None or td is None:
            _audit("describe_table", args, target, "error", start)
            raise ValueError("target Instance and Database are required")
        inst = reachable_instance(ti)
        if inst is None or not resolver.is_object_allowed(
            identity.realm, ti, td, schema, table
        ).allowed:
            _audit("describe_table", args, target, "refused", start)
            raise ValueError(NOT_REACHABLE)
        conn = connect_fn(
            identity=identity, host=inst.host, secret_provider=secret_provider, database=td
        )
        try:
            result = introspect.describe_table(conn, schema, table)
        finally:
            conn.close()
        _audit("describe_table", args, target, "ok", start)
        return result

    @mcp.tool()
    def get_definition(
        object_name: str,
        schema: str = "dbo",
        instance: str | None = None,
        database: str | None = None,
    ) -> dict:
        """Return the text definition of a view, stored procedure, or function."""
        start = time.perf_counter()
        ti = session.resolve_instance(instance)
        td = session.resolve_database(database)
        target = {"instance": ti, "database": td}
        args = {"instance": ti, "database": td, "schema": schema, "object": object_name}
        if ti is None or td is None:
            _audit("get_definition", args, target, "error", start)
            raise ValueError("target Instance and Database are required")
        inst = reachable_instance(ti)
        if inst is None or not resolver.is_object_allowed(
            identity.realm, ti, td, schema, object_name
        ).allowed:
            _audit("get_definition", args, target, "refused", start)
            raise ValueError(NOT_REACHABLE)
        conn = connect_fn(
            identity=identity, host=inst.host, secret_provider=secret_provider, database=td
        )
        try:
            text = introspect.get_definition(conn, schema, object_name)
        finally:
            conn.close()
        _audit("get_definition", args, target, "ok", start)
        return {"definition": text}

    @mcp.tool()
    def trace_lineage(
        object_name: str,
        schema: str = "dbo",
        instance: str | None = None,
        database: str | None = None,
    ) -> dict:
        """Trace an object's upstream/downstream dependencies (cross-source refs marked)."""
        start = time.perf_counter()
        ti = session.resolve_instance(instance)
        td = session.resolve_database(database)
        target = {"instance": ti, "database": td}
        args = {"instance": ti, "database": td, "schema": schema, "object": object_name}
        if ti is None or td is None:
            _audit("trace_lineage", args, target, "error", start)
            raise ValueError("target Instance and Database are required")
        inst = reachable_instance(ti)
        if inst is None or not resolver.is_object_allowed(
            identity.realm, ti, td, schema, object_name
        ).allowed:
            _audit("trace_lineage", args, target, "refused", start)
            raise ValueError(NOT_REACHABLE)
        conn = connect_fn(
            identity=identity, host=inst.host, secret_provider=secret_provider, database=td
        )
        try:
            result = introspect.trace_lineage(conn, schema, object_name)
        finally:
            conn.close()
        # Mark each upstream dependency's reachability rather than dropping any.
        for dep in result["upstream"]:
            if dep["cross_source"]:
                dep["reachable"] = False  # remote/cross-database: surfaced, not resolved
            else:
                dep["reachable"] = resolver.is_object_allowed(
                    identity.realm, ti, dep["database"] or td, dep["schema"] or "dbo", dep["name"]
                ).allowed
        _audit("trace_lineage", args, target, "ok", start)
        return result

    @mcp.tool()
    def profile_table(
        table: str,
        schema: str = "dbo",
        instance: str | None = None,
        database: str | None = None,
        timeout: int | None = None,
    ) -> dict:
        """Profile a table: row count and per-column null/distinct/min/max."""
        start = time.perf_counter()
        ti = session.resolve_instance(instance)
        td = session.resolve_database(database)
        target = {"instance": ti, "database": td}
        args = {"instance": ti, "database": td, "schema": schema, "table": table}
        if ti is None or td is None:
            _audit("profile_table", args, target, "error", start)
            raise ValueError("target Instance and Database are required")
        inst = reachable_instance(ti)
        if inst is None or not resolver.is_object_allowed(
            identity.realm, ti, td, schema, table
        ).allowed:
            _audit("profile_table", args, target, "refused", start)
            raise ValueError(NOT_REACHABLE)
        conn = connect_fn(
            identity=identity, host=inst.host, secret_provider=secret_provider, database=td
        )
        try:
            conn.timeout = resolve_bounds(timeout_s=timeout).timeout_s
            result = profile.profile_table(conn, schema, table)
        finally:
            conn.close()
        _audit("profile_table", args, target, "ok", start)
        return result

    @mcp.tool()
    def profile_column(
        table: str,
        column: str,
        schema: str = "dbo",
        instance: str | None = None,
        database: str | None = None,
        timeout: int | None = None,
    ) -> dict:
        """Profile a single column: counts, min/max, and most frequent values."""
        start = time.perf_counter()
        ti = session.resolve_instance(instance)
        td = session.resolve_database(database)
        target = {"instance": ti, "database": td}
        args = {
            "instance": ti,
            "database": td,
            "schema": schema,
            "table": table,
            "column": column,
        }
        if ti is None or td is None:
            _audit("profile_column", args, target, "error", start)
            raise ValueError("target Instance and Database are required")
        inst = reachable_instance(ti)
        if inst is None or not resolver.is_object_allowed(
            identity.realm, ti, td, schema, table
        ).allowed:
            _audit("profile_column", args, target, "refused", start)
            raise ValueError(NOT_REACHABLE)
        conn = connect_fn(
            identity=identity, host=inst.host, secret_provider=secret_provider, database=td
        )
        try:
            conn.timeout = resolve_bounds(timeout_s=timeout).timeout_s
            result = profile.profile_column(conn, schema, table, column)
        finally:
            conn.close()
        _audit("profile_column", args, target, "ok", start)
        return result

    @mcp.tool()
    def explain_query(
        sql: str, instance: str | None = None, database: str | None = None
    ) -> dict:
        """Return the estimated execution plan for a query without executing it."""
        start = time.perf_counter()
        ti = session.resolve_instance(instance)
        td = session.resolve_database(database)
        target = {"instance": ti, "database": td}

        decision = check_query(sql)
        if not decision.allowed:
            _audit("explain_query", {"sql": sql}, target, "rejected", start)
            raise ValueError(f"query rejected by the read-only gate: {decision.reason}")

        refs = referenced_objects(sql)
        if not resolver.authorize_query(identity.realm, ti, td, refs).allowed:
            _audit("explain_query", {"sql": sql}, target, "refused", start)
            raise ValueError(NOT_REACHABLE)

        if ti is None:
            _audit("explain_query", {"sql": sql}, target, "error", start)
            raise ValueError("no target Instance; pass instance= or set_default_target")
        inst = reachable_instance(ti)
        if inst is None:
            _audit("explain_query", {"sql": sql}, target, "refused", start)
            raise ValueError(NOT_REACHABLE)

        conn = connect_fn(
            identity=identity, host=inst.host, secret_provider=secret_provider, database=td
        )
        try:
            result = explain.explain_query(conn, sql)
        finally:
            conn.close()
        _audit("explain_query", {"sql": sql}, target, "ok", start)
        return result

    def _instance_scoped(tool, args, start, ti, database=None):
        """Resolve + realm-check an Instance, returning an open connection. Audits + raises."""
        target = {"instance": ti, "database": database}
        if ti is None:
            _audit(tool, args, target, "error", start)
            raise ValueError("no target Instance; pass instance= or set_default_target")
        inst = reachable_instance(ti)
        if inst is None or (
            database is not None
            and not resolver.is_database_allowed(identity.realm, ti, database).allowed
        ):
            _audit(tool, args, target, "refused", start)
            raise ValueError(NOT_REACHABLE)
        return connect_fn(
            identity=identity,
            host=inst.host,
            secret_provider=secret_provider,
            database=database,
        )

    @mcp.tool()
    def find_slow_queries(instance: str | None = None, top: int = 20) -> dict:
        """Top cached queries by elapsed time (requires VIEW SERVER STATE)."""
        start = time.perf_counter()
        ti = session.resolve_instance(instance)
        args = {"instance": ti, "top": top}
        conn = _instance_scoped("find_slow_queries", args, start, ti)
        try:
            result = catalog.find_slow_queries(conn, top)
        finally:
            conn.close()
        _audit("find_slow_queries", args, {"instance": ti, "database": None}, "ok", start)
        return result

    @mcp.tool()
    def index_health(
        instance: str | None = None, database: str | None = None, top: int = 50
    ) -> dict:
        """Index usage and missing-index suggestions for a Database."""
        start = time.perf_counter()
        ti = session.resolve_instance(instance)
        td = session.resolve_database(database)
        args = {"instance": ti, "database": td, "top": top}
        conn = _instance_scoped("index_health", args, start, ti, database=td)
        try:
            result = catalog.index_health(conn, top)
        finally:
            conn.close()
        _audit("index_health", args, {"instance": ti, "database": td}, "ok", start)
        return result

    @mcp.tool()
    def list_jobs(instance: str | None = None) -> dict:
        """List SQL Agent jobs and their schedules from msdb."""
        start = time.perf_counter()
        ti = session.resolve_instance(instance)
        args = {"instance": ti}
        conn = _instance_scoped("list_jobs", args, start, ti)
        try:
            result = catalog.list_jobs(conn)
        finally:
            conn.close()
        _audit("list_jobs", args, {"instance": ti, "database": None}, "ok", start)
        return result

    @mcp.tool()
    def list_ssis_packages(instance: str | None = None) -> dict:
        """List SSIS catalog projects and packages (metadata only)."""
        start = time.perf_counter()
        ti = session.resolve_instance(instance)
        args = {"instance": ti}
        conn = _instance_scoped("list_ssis_packages", args, start, ti)
        try:
            result = catalog.list_ssis_packages(conn)
        finally:
            conn.close()
        _audit("list_ssis_packages", args, {"instance": ti, "database": None}, "ok", start)
        return result

    @mcp.tool()
    def list_ssis_executions(instance: str | None = None, top: int = 50) -> dict:
        """List SSIS package execution history from the catalog (metadata only)."""
        start = time.perf_counter()
        ti = session.resolve_instance(instance)
        args = {"instance": ti, "top": top}
        conn = _instance_scoped("list_ssis_executions", args, start, ti)
        try:
            result = catalog.list_ssis_executions(conn, top)
        finally:
            conn.close()
        _audit("list_ssis_executions", args, {"instance": ti, "database": None}, "ok", start)
        return result

    return mcp


def _run_http(server: FastMCP) -> None:
    """Serve over a token-gated loopback HTTP transport (the integrated daemon bridge).

    Used when the server runs as the privileged account and the client connects as
    the unprivileged account, so the two never share a process. See ADR 0005.
    """
    import uvicorn

    from mssql_explorer_mcp.http_auth import BearerTokenASGIMiddleware, resolve_http_config

    config = resolve_http_config(os.environ)
    app = BearerTokenASGIMiddleware(
        server.streamable_http_app(), expected_token=config.token
    )
    uvicorn.run(app, host=config.host, port=config.port)


def main() -> None:
    """Console-script entry point: resolve identity, then run the server.

    Transport defaults to stdio (a private child of the client). Set
    MSSQL_EXPLORER_TRANSPORT=http for the loopback daemon bridge (ADR 0005).
    """
    registry_path = os.environ.get("MSSQL_EXPLORER_REGISTRY", DEFAULT_REGISTRY)
    audit_dir = os.environ.get("MSSQL_EXPLORER_AUDIT_DIR", DEFAULT_AUDIT_DIR)
    integrated_account = os.environ.get("MSSQL_EXPLORER_INTEGRATED_ACCOUNT", "integrated")
    sql_login = os.environ.get("MSSQL_EXPLORER_SQL_LOGIN")
    entra_auth = os.environ.get("MSSQL_EXPLORER_ENTRA_AUTH")
    entra_uid = os.environ.get("MSSQL_EXPLORER_ENTRA_UID")
    identity = resolve_session_identity(
        current_user=getpass.getuser(),
        integrated_account=integrated_account,
        sql_login=sql_login,
        entra_auth=entra_auth,
        entra_uid=entra_uid,
    )
    server = create_server(
        registry_path=Path(registry_path),
        audit_dir=Path(audit_dir),
        identity=identity,
        secret_provider=KeyringSecretProvider(),
    )

    transport = os.environ.get("MSSQL_EXPLORER_TRANSPORT", "stdio").strip().lower()
    if transport == "stdio":
        server.run()
    elif transport == "http":
        _run_http(server)
    else:
        raise ValueError(
            f"unknown MSSQL_EXPLORER_TRANSPORT {transport!r}; use 'stdio' or 'http'"
        )


if __name__ == "__main__":
    main()
