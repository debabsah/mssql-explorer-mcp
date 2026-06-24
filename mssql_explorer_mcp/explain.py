"""Estimated execution plans via SHOWPLAN_XML (the query is never executed).

With SET SHOWPLAN_XML ON, running a statement returns its estimated plan as XML
instead of executing it. The candidate has already passed the read-only gate.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET

_NS = "{http://schemas.microsoft.com/sqlserver/2004/07/showplan}"


def _operators(plan_xml: str) -> list[dict]:
    """Extract operator/cost highlights from a plan so expensive nodes are visible."""
    try:
        root = ET.fromstring(plan_xml)
    except ET.ParseError:
        return []
    operators = []
    for relop in root.iter(f"{_NS}RelOp"):
        rows = relop.get("EstimateRows")
        cost = relop.get("EstimatedTotalSubtreeCost")
        operators.append(
            {
                "physical_op": relop.get("PhysicalOp"),
                "logical_op": relop.get("LogicalOp"),
                "estimated_rows": float(rows) if rows is not None else None,
                "subtree_cost": float(cost) if cost is not None else None,
            }
        )
    return operators


def explain_query(conn, sql: str) -> dict:
    """Return the estimated plan (XML + operator highlights) without executing `sql`."""
    cur = conn.cursor()
    cur.execute("SET SHOWPLAN_XML ON")
    try:
        cur.execute(sql)
        parts: list[str] = []
        while True:
            try:
                rows = cur.fetchall()
            except Exception:
                rows = []
            parts.extend(r[0] for r in rows if r and r[0])
            if not cur.nextset():
                break
    finally:
        cur.execute("SET SHOWPLAN_XML OFF")

    plan_xml = "".join(parts)
    return {"plan_xml": plan_xml, "operators": _operators(plan_xml)}
