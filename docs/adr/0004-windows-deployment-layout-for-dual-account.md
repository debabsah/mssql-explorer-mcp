# Windows deployment layout when the daemon runs under a separate account

Status: accepted

When the loopback daemon (ADR 0005) runs under a different Windows account than the AI client, both accounts must be able to reach the same install. A per-user install under either account would leave the toolchain on only that account's PATH and profile, breaking the other account's sessions (the "environment paths configured for that account" problem). To avoid this:

- **Install Python for all users** (per-machine, system PATH) so both accounts resolve the same interpreter. Run the installer with the all-users option.
- **Place the MCP in a shared directory both accounts can read and execute** (for example `C:\Tools\mssql-explorer-mcp\`), holding the code, the project `.venv`, `instances.yaml`, and the append-only audit log. Never a user profile.
- **Invoke the server by absolute path** to the venv interpreter in the client config (for example `C:\Tools\mssql-explorer-mcp\.venv\Scripts\python.exe`), so neither account's PATH matters at runtime.
- **Use `uv` only for setup** (create the venv, sync dependencies); runtime depends only on the absolute venv Python.
- **Store SQL Login secrets in Windows Credential Manager under the account that opens SQL-login sessions.** DPAPI is per-user, so that account must own the secret. Integrated-authentication sessions need no stored secret.

## Consequences

- A single shared audit log captures sessions from both accounts.
- Replicating onto a new machine means repeating the all-users Python install plus the shared-directory placement, not a per-user install.
