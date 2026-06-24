# Microsoft Entra ID (Azure AD) authentication as a third mode

Status: accepted

ADR 0001 established two session identities: Windows Integrated Authentication and SQL Login. SQL Server instances reached through Microsoft Entra ID (formerly Azure AD), including Azure SQL Database and Entra-enabled instances, need neither. They authenticate through an Entra flow that ODBC Driver 18 performs via the `Authentication=` connection keyword. We add a third session kind, `entra`, rather than overloading the existing two.

## Decision

- A new `kind="entra"` `SessionIdentity` carries the ODBC `Authentication` method (for example `ActiveDirectoryServicePrincipal`) and an optional principal in `login` (the UPN, application id, or user-assigned managed-identity client id). The connection string emits `Authentication=<method>`, plus `UID` and `PWD` only where the method requires them.
- Supported methods: `ActiveDirectoryPassword`, `ActiveDirectoryServicePrincipal`, `ActiveDirectoryManagedIdentity`, `ActiveDirectoryDefault`, `ActiveDirectoryIntegrated`. `ActiveDirectoryInteractive` is excluded: it opens a browser MFA flow, which is unsuitable for a non-interactive server or daemon.
- Secrets (a user password or a client secret) come from the same OS secret store as SQL Logins, for the two methods that need one (`ActiveDirectoryPassword`, `ActiveDirectoryServicePrincipal`), keyed by the principal in `login`. Managed identity, the default credential chain, and integrated single sign-on authenticate without a stored secret.
- The realm is the fixed label `entra` (mirroring the fixed `integrated` realm); instances reachable via Entra are tagged `realm: entra` in the registry. The access resolver is unchanged, since it already filters on the realm string.
- Selection is explicit: setting `MSSQL_EXPLORER_ENTRA_AUTH` (and `MSSQL_EXPLORER_ENTRA_UID` where the method needs a principal) chooses the Entra path; otherwise the integrated and SQL-login auto-detection of ADR 0001 applies. A session is still one identity, fixed at launch.

## Considered options

- **Overload the SQL Login path with an `Authentication` keyword.** Rejected. The two have different connection-string shapes and different secret semantics (managed identity and default carry no secret), so a separate kind keeps each branch simple and explicit.
- **Support raw access tokens (the `SQL_COPT_SS_ACCESS_TOKEN` connection attribute).** Deferred. It requires acquiring and refreshing a token out of band and passing it via pyodbc `attrs_before`, which is more machinery than the connection-string methods. It can be added later as another method without changing the model.

## Consequences

- Entra works cross-platform (Linux, macOS, Windows) with ODBC Driver 18; like SQL Login, it does not need the Windows loopback daemon.
- Adding a future Entra method is a one-line addition to the supported set (and to the secret set if it carries one).
- The read-only guarantees are unchanged: Entra sessions pass the same parser gate, registry, and audit log as every other mode.
