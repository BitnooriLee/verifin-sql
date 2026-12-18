import pytest
from fastapi.testclient import TestClient

from app import app

client = TestClient(app)


def post(sql, advisor_id=2):
    headers = {} if advisor_id is None else {"X-Advisor-Id": str(advisor_id)}
    return client.post("/query", json={"sql": sql}, headers=headers)


def test_advisor_sees_own_customers(conn):
    expected = conn.execute(
        "SELECT count(*) FROM customers WHERE advisor_id = 2"
    ).fetchone()[0]
    r = post("SELECT id FROM customers")
    assert r.status_code == 200
    assert r.json()["row_count"] == expected


def test_advisor_without_customers_sees_zero():
    r = post("SELECT count(*) FROM customers", advisor_id=5)
    assert r.status_code == 200
    assert r.json()["rows"][0]["count"] == 0


def test_guard_rejection_is_400():
    r = post("DROP TABLE customers")
    assert r.status_code == 400
    assert "SELECT" in r.json()["detail"]


def test_bad_column_is_400_not_500():
    r = post("SELECT no_such_column FROM customers")
    assert r.status_code == 400
    assert r.json()["detail"] == "invalid query"   # DB 내부 메시지가 새지 않음


def test_missing_header_is_422():
    r = post("SELECT 1", advisor_id=None)
    assert r.status_code == 422