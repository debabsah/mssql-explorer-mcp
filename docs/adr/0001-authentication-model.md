# Authentication model: per-session single identity, the privileged password never stored

Status: accepted

The server reaches its SQL Server instances two ways: Windows Integrated Authentication through a privileged domain account (most of the estate), and one or two SQL Logins for specific databases that Windows authentication cannot reach. We chose a **per-session single identity**: a session runs as *either* the integrated realm *or* one SQL Login, never both. The integrated path is used by launching the host process under the privileged account's Windows identity (run-as), so that account's password is **never stored**; SQL Login passwords are stored encrypted in an OS secret store (Windows Credential Manager, DPAPI-backed). A session **auto-detects** its mode: if it is running as the configured privileged account it uses Windows Integrated Authentication, otherwise it requires a named SQL Login.

## Considered options

- **Store the privileged password (encrypted) and impersonate.** Rejected. It parks a privileged, broad-access domain credential on disk under LLM control (a security review would flag it), and in-process Kerberos impersonation across many remote instances is less reliable than an inherited run-as token.
- **SQL Mixed Mode with SQL Logins as the primary path.** Rejected. It depends on a server-level setting the DBAs control, needs a login created on every instance, and throws away the passwordless Windows-auth advantage.
- **Per-target auth mixed within a single session.** Rejected. Session-level selection is simpler and produces clearer "this target is not reachable as your current identity" errors.

## Consequences

- The only secrets written to disk are the narrow, low-privilege SQL Logins; the privileged credential is never persisted.
- Using the integrated path requires launching the host under the privileged account (run-as), mirroring a normal SQL Server Management Studio workflow.
- The instance registry tags each target with the realm it belongs to, so the server only exposes targets reachable by the current session identity.
