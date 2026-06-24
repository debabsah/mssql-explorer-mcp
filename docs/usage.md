# Using the SQL Server MCP day to day

A plain-English guide to actually querying through the MCP once the daemon is up
(see `docs/adr/0005-loopback-daemon-bridge.md` for standing the daemon up). It explains the three
things that decide whether a call succeeds, the normal workflow, and a set of
worked situations you can copy.

Throughout, the examples use a made-up instance label `PRD-FIN` and database
`Finance` with allowed schemas `dbo` and `INFORMATION_SCHEMA`. Substitute your own
instance label and database name (for example the `LOWRISK-1` / `BIExperimental`
you configured). The instance label is the name you gave it in `instances.yaml`,
not the server's DNS alias.

## The mental model: three things decide every call

1. Context: which instance and which database. Every query has to know both. You
   can give them once as a default and then stop repeating them.
2. Schema and allowlist: what your SQL actually touches. Your query only succeeds
   if every object it references lives in an allowed schema. You allow schemas per
   database in `instances.yaml` (`allow_schemas`). An unqualified table name like
   `Customers` is treated as `dbo.Customers`.
3. The read-only gate: what kind of statement it is. Reads (SELECT) pass; anything
   that writes or changes state (INSERT, UPDATE, DELETE, DROP, EXEC, and so on) is
   rejected before it ever reaches the server.

Everything is deny-by-default. If a database, schema, or object is not explicitly
allowed in `instances.yaml`, it is refused. This is intentional: the registry is
the wall.

## Steady-state workflow

1. Start the daemon once (as the privileged account), per `docs/adr/0005-loopback-daemon-bridge.md`.
2. Set your default target once: instance and database. After this you do not
   repeat them.
3. Ask your questions normally. As long as you stay in an allowed schema (for
   example `dbo` or `INFORMATION_SCHEMA`), the gate stays out of your way.
4. Re-set the default only when you restart the daemon, or when you want to point
   at a different instance or database.

A note on where the default lives: it is stored in the daemon process, not your
Claude session. So it persists across queries and even survives restarting Claude,
but it resets when you restart the daemon. Set it once after each daemon launch.

## Situations (copy these)

### 1. Beginning a work session: set the default target

> Using the sqlserver MCP, call set_default_target with instance=PRD-FIN and
> database=Finance. Confirm it is set, then stop.

After this, queries can omit instance and database.

### 2. See what schemas exist

> Run this query: SELECT SCHEMA_NAME FROM INFORMATION_SCHEMA.SCHEMATA ORDER BY
> SCHEMA_NAME

`INFORMATION_SCHEMA` is an allowed schema and exists in every database, so this
works once your default database is set. Expect built-in schemas (`dbo`, `sys`,
`guest`, the `db_*` role schemas, `INFORMATION_SCHEMA`); any others are
user-defined.

### 3. See what tables exist

> Run this query: SELECT TABLE_SCHEMA, TABLE_NAME FROM INFORMATION_SCHEMA.TABLES
> ORDER BY TABLE_SCHEMA, TABLE_NAME

If it returns nothing, the database simply has no user tables.

### 4. Run a normal read

> Run this query: SELECT TOP 100 * FROM Customers

`Customers` is unqualified, so it is read as `dbo.Customers`. Because `dbo` is
allowed and the default database is set, this passes the gate, connects, and
returns rows (subject to the row cap).

### 5. Query a different database just once, without changing your default

> Run this query against database=Reporting: SELECT TOP 10 * FROM SalesSummary

Passing `database` (and `instance` if it differs) on the single call overrides the
default for that call only. Your default target is unchanged afterward. This only
works if `Reporting` (and the object's schema) is allowed in `instances.yaml`.

### 6. Switch your default to a different database for the rest of the session

> Call set_default_target with database=Reporting. Then run: SELECT TOP 10 * FROM
> SalesSummary

From here on, calls that omit `database` use `Reporting`.

### 7. A query that gets refused, and how to read it

> Run this query: SELECT * FROM hr.Salaries

If `hr` is not in `allow_schemas`, the response is "not reachable as the current
identity". That message is the registry gate refusing the object. It is
deliberately vague: it never says whether the object exists or which rule denied
it. It is not a SQL Server permission error, and nothing was sent to the server.
To allow `hr`, see situation 9.

### 8. A query refused because there is no database context

> Run this query: SELECT * FROM INFORMATION_SCHEMA.TABLES

If you have not set a default database and do not pass one, the gate cannot tell
which database the object is in, so it refuses with the same "not reachable"
message. Fix: set the default (situation 1) or pass `database=` on the call.

### 9. A write or change attempt (blocked by a different wall)

> Run this query: UPDATE Customers SET status = 'X'

The response says the query was "rejected by the read-only gate". This is a
different wall from situation 7: the read-only gate rejects the statement because
it writes, regardless of which schema it touches. The same applies to INSERT,
DELETE, DROP, ALTER, EXEC, and so on. This server is read-only by design.

### 10. You need a schema or database that is currently denied

This is a config change, not something you can do from a prompt. Edit
`instances.yaml`: add the database, or add the schema to that database's
`allow_schemas`, or remove an object from `deny_objects`. Then restart the daemon
(the registry is read only at startup; there is no live reload). Reconnect the MCP
in Claude afterward.

### 11. After restarting the daemon

The default target is gone (it lived in the old process). Re-run situation 1 to set
it again before querying.

## Reading the three kinds of error

| What you see | What it means | What to do |
| --- | --- | --- |
| "not reachable as the current identity" | The registry gate refused the object: schema not allowed, database not allowed, or no database context. Nothing reached SQL Server. | Set/confirm the database context; check the schema is in `allow_schemas` (situations 1, 8, 9). |
| "rejected by the read-only gate" | The statement writes or changes state. | Rewrite as a read (SELECT), or accept that this action is not permitted here. |
| A SQL Server message (login, permission, database access, login timeout) | The call passed the gate and reached the server; the failure is at the SQL or network layer. | This is a real server-side issue (permissions, the DNS alias, the database being offline). Involve the DBA if it is a permission grant. |

The first two are this server's own walls and never touch SQL Server. Only the
third is the database talking back.
