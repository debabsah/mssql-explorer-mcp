# Build a custom SQL Server explorer MCP instead of adopting Data API Builder

Status: accepted

Microsoft's official "SQL MCP Server" is built on Data API Builder (DAB, a .NET engine) and exposes config-declared entities from a database under role-based access control. Our need is different: ad-hoc, read-only, natural-language exploration across many on-prem instances and hundreds of databases. Declaring DAB entities for that whole surface would mean authoring thousands of entity configs, so we are building a thin custom MCP that discovers instances and databases, introspects schema, and runs gated read-only queries. It is implemented in Python (the team's stack) with `pyodbc` + ODBC Driver 18.

## Considered options

- **Adopt Data API Builder**, rejected for estate-wide ad-hoc exploration because of the entity-declaration overhead. It remains the right choice if a governed, declared-entity API is ever needed for a specific database. DAB does support on-prem SQL Server with `Trusted_Connection`, so this rejection is about fit, not capability.
- **.NET / C#**, offers better single-file-exe portability and slightly cleaner integrated-auth ergonomics. Rejected because the team maintains Python long-term and the portability gap is closeable (vendored runtime; ODBC Driver 18 is already present wherever SSMS runs).

## Consequences

- We own maintenance of the explorer, including read-only enforcement, which DAB would have provided via RBAC.
- Python portability to the locked-down host machine must be solved in the packaging branch (vendored runtime or a one-file build).
