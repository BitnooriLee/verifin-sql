import pytest
from db import run_query
from guard import GuardError


def test_advisor_sees_only_own_customers(conn):
    expected = conn.execute(
        "SELECT count(*) FROM customers WHERE advisor_id = 2"
    ).fetchone()[0]
    rows = run_query(2, "SELECT id FROM customers")
    assert expected > 0
    assert len(rows) == expected


def test_guard_runs_before_db():
    with pytest.raises(GuardError):
        run_query(2, "DROP TABLE customers")