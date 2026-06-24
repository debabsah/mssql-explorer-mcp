# Contributing

Thanks for your interest. This is a read-only SQL Server exploration MCP server. Contributions that keep it read-only, safe, and portable are welcome.

## Development setup

This is a `uv`-managed project.

```sh
uv sync
uv run pytest -m "not integration"
```

The unit suite needs no database and no ODBC driver. Live integration tests need a Dockerized SQL Server; see `tests/integration/README.md`.

## Ground rules

- **Read-only is the contract.** Every tool must pass the read-only parser gate and the deny-by-default registry. Nothing may execute a write; when a change is needed the server authors SQL for a human to run.
- **The parser is pinned.** The gate's guarantees depend on `sqlglot`'s parse trees, so the version is pinned exactly. Do not bump it without re-running `tests/test_gate.py` against the hostile-input suite; treat a bump as a security change.
- **Tests first.** Add or update tests with every change. The suite is the safety net for the read-only invariant.
- **Keep it portable.** The core install and the unit suite must run without an ODBC driver or a database. Database-specific code belongs behind the `mssql` extra.

## Proposing changes

Open an issue describing the change before a large PR, so scope can be agreed first. Keep PRs small and focused, with plain, descriptive commit messages.

## Security

Please report vulnerabilities privately; see [SECURITY.md](SECURITY.md). Do not open a public issue for a security problem.

## License

By contributing you agree that your contributions are licensed under the project's Apache-2.0 license.
