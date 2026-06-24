"""Discovery projections: turn registry objects into client-facing rows.

These projections deliberately expose only navigation fields. Access-control
detail (allowed schemas, denied objects) must never reach the client, since
deny_objects names can themselves be sensitive.
"""

from __future__ import annotations

from mssql_explorer_mcp.registry import Instance


def list_instances(instances: list[Instance]) -> list[dict]:
    """Project Instances to discovery rows: label, DNS alias, realm, nothing else."""
    return [
        {"label": inst.label, "dns_alias": inst.host, "realm": inst.realm}
        for inst in instances
    ]
