# Glossary

Terms used across this project's docs and ADRs. Design and implementation decisions live in `docs/adr/`.

**Instance**:
A running SQL Server engine reached by its DNS alias (plus optional named-instance or port). A connection targets one Instance at a time.

**DNS alias**:
The network DNS name used to reach an Instance, decoupled from the physical host so a connection target stays constant across server upgrades or migrations (the DNS record is re-pointed to the new host). The registry stores this alias as an Instance's connection target.

**Database**:
A logical catalog inside an Instance. A query runs against one Database on one Instance.

**Windows Integrated Authentication**:
Logging in to an Instance with the process's own Windows identity, supplying no password to the application. In the registry this realm is named `integrated`.

**SQL Login**:
A username and password credential defined inside one Instance (not in Active Directory), for Databases that Windows Integrated Authentication cannot reach. Passwords are stored in an OS secret store, never in config files.

**Privileged account**:
The Windows or Active Directory account the loopback daemon runs under when it needs broader reach than the AI client's own account (see ADR 0005). It is used by running the daemon under its identity, so its password is never stored on disk. The recommended choice is a dedicated read-only account rather than a write-capable one.

**Unprivileged account**:
The ordinary account the AI client runs under. In the daemon model it never opens a SQL connection itself; it talks to the loopback daemon over a token-gated loopback port.

**Session identity**:
The single credential a running server session operates as, either Windows Integrated Authentication or one SQL Login. Fixed at launch for the life of the session; the two are never combined within one session.
