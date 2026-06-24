# The daemon runs under a separate account, decoupled from the client

Status: accepted

ADR 0001 assumed an integrated session works "by launching the host process under its Windows identity." Validation showed that is incomplete. An AI client such as Claude Code is typically installed per-user under an unprivileged account, and Windows Integrated Authentication binds to the **process token**: a SQL connection opened with `Trusted_Connection=yes` authenticates as whatever account owns the process. Because the MCP server is a stdio **child** of the client, it inherits the unprivileged account's token, not the privileged one. The only way to make a stdio server connect as the privileged account is to launch the entire client stack as that account (run-as), which abandons the user's per-user client profile and session, and the scripted `runas` to do it is commonly flagged by endpoint security as lateral-movement behaviour.

Decision: when the connection needs a different identity than the client, the MCP server runs as a **long-lived loopback HTTP daemon under that identity**, and the client (running as the unprivileged account) connects to it over `127.0.0.1` instead of spawning it. The daemon process holds the privileged token, so its connections authenticate as that account; the client's identity is irrelevant to SQL. This **decouples the agent's identity from the connection's identity**: the agent stays unprivileged while a narrow connection broker holds the privileged identity, which is the correct least-privilege posture, because the AI, and any prompt injection flowing through it, never runs as the write-capable account.

Transport is selected by `MSSQL_EXPLORER_TRANSPORT` (`stdio` default, `http` for the daemon). The HTTP transport binds **loopback only** (refusing any routable address) and requires a **bearer token** (`MSSQL_EXPLORER_HTTP_TOKEN`), compared in constant time, because a loopback port has no OS-level access control and any local process could otherwise reach the daemon. The daemon is launched once per work session via a Windows "run as different user" shortcut (the shell credential prompt, not a scripted `runas`), so the privileged account's password is **never stored on disk** (consistent with ADR 0001) and the lateral-movement signature is avoided.

This is a **bridge**. The intended end state is a dedicated read-only account (ADR 0003). If that account is a SQL Login, the client reverts to plain stdio and this daemon disappears. If it is a read-only AD account, this same daemon mechanism carries it, but as an unprivileged identity.

## Considered options

- **Run the whole client stack as the privileged account (run-as).** Rejected. It loses the per-user client profile and session, requires a copy of the client executable readable by that account, and the scripted `runas` trips endpoint security. It also runs the agent itself as the privileged, write-capable account, the opposite of least privilege.
- **A hardened named-pipe relay (a stdio shim to an ACL'd pipe).** Deferred. A named pipe enforces caller identity at the OS layer (stronger than a shared secret against other local accounts), but it is materially more code, Windows-only (hurting the macOS and Docker dev loop), and largely thrown away once a dedicated read-only account lands. Token-gated loopback HTTP is the right cost for a bridge.
- **Per-connection impersonation (LogonUser plus ImpersonateLoggedOnUser, or `runas /netonly`).** Rejected. It requires the privileged account's password available to the unprivileged process at connect time, violating ADR 0001's core promise, and is exactly the credential-handling pattern endpoint security flags.

## Consequences

- A new loopback surface exposes the daemon's database access to local processes; it is gated by the bearer token plus loopback-only binding, and the token must live in a file readable only by the unprivileged account.
- While the daemon runs as a write-capable account, the database is not the wall; the read-only parser **gate is** (ADR 0003's soft wall). The gate was hardened accordingly (UDF, sequence, and linked-server gaps closed, the parser pinned) before pointing the daemon at any live instance.
- stdio remains the default and the path the unit suite exercises end to end; the HTTP path's auth logic is unit-tested and was smoke-tested against a live server.
- The audit log records the privileged account as the session identity, since the daemon process runs as it.
