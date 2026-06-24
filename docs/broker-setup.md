# Broker setup: running the loopback daemon

When the database connection needs a different account than the one your AI client runs as (the common case on-prem with Windows authentication), run the server as a loopback HTTP daemon under that account. The client then connects to the daemon over `127.0.0.1` instead of spawning it, so the client's identity is irrelevant to SQL. See `docs/adr/0005-loopback-daemon-bridge.md` for the rationale. This is the operator runbook.

## Choose the daemon's account

Recommended: a **dedicated read-only account** (a read-only SQL Login, or a least-privilege read-only AD account). Then the database itself enforces read-only and the parser gate is defense in depth. Running the daemon as a write-capable privileged account works as a transitional bridge, but then the parser gate is the only wall, so do it only with eyes open and read [SECURITY.md](../SECURITY.md) first.

## 1. Install so both accounts can run it (Windows)

If the daemon's account differs from the client's account, follow `docs/adr/0004-windows-deployment-layout-for-dual-account.md`: install Python for all users, place the project in a shared directory both accounts can read and execute (for example `C:\Tools\mssql-explorer-mcp\`), and reference the venv interpreter by absolute path. This keeps a single install reachable from both accounts.

## 2. Configure the registry

Copy `instances.example.yaml` to `instances.yaml` and list only what should be reachable (deny-by-default). For a Windows-authentication instance set `realm: integrated`; for a SQL Login set `realm` to the login name.

## 3. Generate a bearer token

A loopback port has no OS-level access control, so a bearer token gates the daemon against other local processes. Generate one:

```sh
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Store it in a file readable only by the daemon's account, and never commit it.

## 4. Launch the daemon under the chosen account

Set these environment variables, then start the server:

| Variable | Value |
| --- | --- |
| `MSSQL_EXPLORER_TRANSPORT` | `http` |
| `MSSQL_EXPLORER_HTTP_TOKEN` | the token from step 3 |
| `MSSQL_EXPLORER_HTTP_HOST` | `127.0.0.1` (default) |
| `MSSQL_EXPLORER_HTTP_PORT` | `8765` (default) |
| `MSSQL_EXPLORER_REGISTRY` | path to `instances.yaml` |
| `MSSQL_EXPLORER_AUDIT_DIR` | path to the audit-log directory |
| `MSSQL_EXPLORER_INTEGRATED_ACCOUNT` | the OS account name that selects Windows Integrated Authentication (only for the integrated realm) |
| `MSSQL_EXPLORER_SQL_LOGIN` | the SQL Login name (only for a SQL Login session) |

```sh
python -m mssql_explorer_mcp.server
```

On Windows, start it under the daemon's account using the "Run as different user" shell option (the credential prompt), not a scripted `runas`. That way the account's password is never stored on disk and you avoid the lateral-movement signature that endpoint security flags. Leave the process running for the work session.

## 5. Point the client at the daemon

Copy `mcp.http.example.json` to your client's `.mcp.json` under the account that runs the AI client. Use the same token in the `Authorization: Bearer` header and the same host and port as the daemon.

## 6. Validate before using it for real

1. **Auth gate:** a request with no token and a request with a wrong token must both return `401`.
2. **End to end:** from the client, connect, run one real read, then attempt one write or one out-of-scope object; the write must be refused by the read-only gate and the out-of-scope object by the registry.
3. **Audit:** confirm the audit log under `MSSQL_EXPLORER_AUDIT_DIR/<date>/<identity>.jsonl` records each call.

Stand the daemon up against one low-risk, non-production instance first, with the DBA in the loop, then widen the registry.

## Notes

- The HTTP transport binds loopback only and refuses any routable address.
- The default target (`set_default_target`) lives in the daemon process, so it survives client restarts but resets when you restart the daemon. Set it again at the start of each session.
