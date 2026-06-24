from mssql_explorer_mcp.session import SessionState


def test_default_target_used_when_arg_omitted():
    state = SessionState()
    state.set_default_target(instance="PRD-FIN", database="Finance")
    assert state.resolve_instance() == "PRD-FIN"
    assert state.resolve_database() == "Finance"


def test_explicit_arg_overrides_default():
    state = SessionState(default_instance="PRD-FIN", default_database="Finance")
    assert state.resolve_instance("PRD-ETL") == "PRD-ETL"
    assert state.resolve_database("Staging") == "Staging"


def test_set_default_target_partial_update_keeps_other():
    state = SessionState(default_instance="A", default_database="B")
    state.set_default_target(database="C")
    assert state.default_instance == "A"
    assert state.default_database == "C"


def test_resolve_returns_none_when_no_default_and_no_arg():
    state = SessionState()
    assert state.resolve_instance() is None
    assert state.resolve_database() is None
