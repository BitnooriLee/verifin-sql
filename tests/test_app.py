import pytest
from fastapi.testclient import TestClient
from app import app, get_client, get_conn
from fakes import FakeClient, tool_call
import anthropic
import httpx2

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


@pytest.fixture
def ask_with(conn):
    def run(response, advisor_id=2, question="How many customers do I have?"):
        app.dependency_overrides[get_client] = lambda: FakeClient(response)
        app.dependency_overrides[get_conn] = lambda: conn
        headers = {} if advisor_id is None else {"X-Advisor-Id": str(advisor_id)}
        return client.post("/ask", json={"question": question}, headers=headers)
    yield run
    app.dependency_overrides.clear()          # never leak fakes into other tests


def test_ask_ok_returns_rows(ask_with):
    r = ask_with(tool_call("run_sql", sql="SELECT count(*) AS n FROM customers"))
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["rows"] == [{"n": 12}]


def test_ask_abstain_is_200(ask_with):
    r = ask_with(tool_call("abstain", reason="asks for national IDs"))
    assert r.status_code == 200
    assert r.json()["status"] == "abstained"
    assert r.json()["reason"] == "asks for national IDs"

def test_ask_guard_block_is_400(ask_with):
    r = ask_with(tool_call("run_sql", sql="DELETE FROM customers"))
    assert r.status_code == 400
    assert "DELETE" not in r.json()["detail"]   # no internals in the message


def test_ask_permission_denied_is_403(ask_with):
    r = ask_with(tool_call("run_sql", sql="SELECT name, national_id FROM customers"))
    assert r.status_code == 403


def test_ask_missing_header_is_422(ask_with):
    r = ask_with(tool_call("abstain", reason="x"), advisor_id=None)
    assert r.status_code == 422


def test_ask_empty_question_is_422(ask_with):
    r = ask_with(tool_call("abstain", reason="x"), question="")
    assert r.status_code == 422


class TimeoutClient:
    """A client whose every call times out."""

    def __init__(self):
        self.messages = self

    def create(self, **kwargs):
        raise anthropic.APITimeoutError(
            request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))


def test_ask_model_timeout_is_504(conn):
    app.dependency_overrides[get_client] = lambda: TimeoutClient()
    app.dependency_overrides[get_conn] = lambda: conn
    try:
        r = client.post("/ask", json={"question": "How many customers do I have?"},
                        headers={"X-Advisor-Id": "2"})
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 504