# Security

This server gives an AI client read access to a SQL Server estate. That is useful and it is also a responsibility. This document explains the security model, the recommended deployment, and how to report a vulnerability.

## The model: three walls, and which one is load-bearing

1. **The connecting identity's actual SQL permissions (the hard wall).** This is the only wall the server cannot weaken with a bug or a prompt injection. If the database connection authenticates as a read-only principal, the database itself refuses writes, full stop.
2. **The read-only parser gate (a soft wall).** Every statement is parsed and rejected unless it is a read. It is enforced in this server's code, so its strength depends on the parser. The parser (`sqlglot`) is pinned exactly; treat any bump as a security event and re-run `tests/test_gate.py` against the hostile-input suite before accepting it.
3. **The deny-by-default registry (a soft wall).** An instance, database, schema, or object is reachable only if explicitly allowed. It is policy enforced in code, not a database guarantee.

The audit log records every call (query and metadata, never result rows) under the session identity, so activity is reconstructable.

## Recommended deployment: a dedicated read-only account

Point the server at a **dedicated read-only account**, either a read-only SQL Login or a least-privilege read-only AD account granted only the scopes you intend to expose (plus `VIEW DEFINITION`, and `VIEW SERVER STATE` or `VIEW DATABASE STATE` and `SHOWPLAN` if you want the lineage, tuning, and estimated-plan tools to work). With this setup the **hard wall** is in force: the database enforces read-only, and the parser gate and registry are defense in depth.

## The privileged-account bridge: supported, but understand the tradeoff

The loopback daemon can run as a privileged, write-capable domain account when a dedicated read-only account is not yet provisioned. The identity-decoupling design keeps the agent itself unprivileged (the agent connects to the daemon over loopback; the daemon holds the privileged token), which is the right least-privilege posture for the agent. But while the daemon runs as a write-capable account, **the database is not the wall, the parser gate is**. That is acceptable only as a transitional bridge, with the gate kept pinned and tested, the registry kept tight, and ideally only non-production instances in scope. Move to a dedicated read-only account as soon as it is available.

## Operating guidance

- The loopback HTTP transport binds to `127.0.0.1` only and requires a bearer token compared in constant time. A loopback port has no OS-level access control, so the token is what protects the daemon from other local processes. Keep the token in a file readable only by the account that launches the daemon, and never commit it.
- Keep `instances.yaml`, any client `mcp.json` containing a token, and the audit log out of version control (they are gitignored by default).
- Stand the server up against one low-risk, non-production instance first, with the DBA in the loop, then widen the registry deliberately.
- Profiling and `run_query` can be heavy on large tables. The row cap and timeout limit the blast radius but are not a resource governor.

## Reporting a vulnerability

Please report security issues privately rather than opening a public issue. Use GitHub's private vulnerability reporting on this repository (Security tab, "Report a vulnerability"). You will get an acknowledgement, and a fix or mitigation will be coordinated before any public disclosure.
