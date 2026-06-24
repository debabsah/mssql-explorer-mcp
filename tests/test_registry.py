from pathlib import Path

from mssql_explorer_mcp.registry import load_registry


def _write(tmp_path: Path, text: str) -> Path:
    p = tmp_path / "instances.yaml"
    p.write_text(text)
    return p


def test_load_registry_parses_full_instance(tmp_path: Path):
    path = _write(
        tmp_path,
        """
instances:
  - label: PRD-FIN
    host: sql-finance.example.local
    realm: integrated
    databases:
      - name: Finance
        allow_schemas: [reporting, ref]
        deny_objects: [reporting.vEmployeeSSN]
""",
    )

    instances = load_registry(path)

    assert len(instances) == 1
    inst = instances[0]
    assert inst.label == "PRD-FIN"
    assert inst.host == "sql-finance.example.local"
    assert inst.realm == "integrated"
    assert len(inst.databases) == 1
    db = inst.databases[0]
    assert db.name == "Finance"
    assert db.allow_schemas == ["reporting", "ref"]
    assert db.deny_objects == ["reporting.vEmployeeSSN"]


def test_load_registry_defaults_missing_database_carveouts(tmp_path: Path):
    path = _write(
        tmp_path,
        """
instances:
  - label: PRD-ETL
    host: sql-etl.example.local
    realm: svc_reporting
    databases:
      - name: Staging
""",
    )

    inst = load_registry(path)[0]

    assert inst.realm == "svc_reporting"
    db = inst.databases[0]
    assert db.allow_schemas == []
    assert db.deny_objects == []


def test_load_registry_defaults_missing_databases_list(tmp_path: Path):
    path = _write(
        tmp_path,
        """
instances:
  - label: PRD-DW
    host: sql-dw.example.local
    realm: integrated
""",
    )

    inst = load_registry(path)[0]

    assert inst.databases == []


def test_load_registry_parses_multiple_instances(tmp_path: Path):
    path = _write(
        tmp_path,
        """
instances:
  - label: A
    host: sql-a.example.local
    realm: integrated
  - label: B
    host: sql-b.example.local
    realm: svc_reporting
""",
    )

    instances = load_registry(path)

    assert [i.label for i in instances] == ["A", "B"]
    assert [i.realm for i in instances] == ["integrated", "svc_reporting"]
