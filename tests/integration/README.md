# Integration tests

These tests run against a live SQL Server in Docker. They are marked
`integration` and are skipped automatically when `pyodbc` is not installed or the
server is not reachable, so the default unit run stays portable.

## Prerequisites

1. A system ODBC stack: **unixODBC** + **Microsoft ODBC Driver 18 for SQL Server**.
   - macOS: `brew install unixodbc` then the `msodbcsql18` formula from Microsoft's tap.
   - The driver is a system install, not a Python package.
2. The Python `mssql` extra (provides `pyodbc`):

   ```sh
   uv sync --extra mssql
   ```

## Run

```sh
# 1. Start the Docker SQL Server fixture (from the repo root).
docker compose up -d

# 2. Wait until it is accepting connections (first start pulls the image and
#    initialises; this can take a minute, longer under arm64 emulation).

# 3. Run the integration suite.
uv run pytest -m integration

# 4. Tear down.
docker compose down -v
```

The smoke test only opens a read connection and runs `SELECT 1` to prove the
fixture and the test seam are wired. Seeding a sample Database (e.g.
WideWorldImporters) for the schema/profiling/lineage tools arrives with the
slices that need it.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `MSSQL_SA_PASSWORD` | `Str0ng!Passw0rd` | SA password (compose and tests share it) |
| `MSSQL_EXPLORER_TEST_HOST` | `localhost,1433` | server / port the test connects to |
| `MSSQL_EXPLORER_TEST_DRIVER` | `ODBC Driver 18 for SQL Server` | ODBC driver name |
