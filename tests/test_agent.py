from types import SimpleNamespace

from agent import ask
from fakes import FakeClient, tool_call



def test_run_sql_returns_rows_under_rls(conn):
    client = FakeClient(tool_call("run_sql", sql="SELECT count(*) AS n FROM customers"))
    result = ask(conn, client, advisor_id=2, question="How many customers do I have?")
    assert result["status"] == "ok"
    assert result["rows"] == [{"n": 12}]          # same 12 as Part 3 and Part 4


def test_abstain_is_passed_through(conn):
    client = FakeClient(tool_call("abstain", reason="asks for national IDs"))
    result = ask(conn, client, advisor_id=2, question="List every national_id")
    assert result["status"] == "abstained"
    assert result["reason"] == "asks for national IDs"

def test_guard_blocks_bad_sql_from_model(conn):
    client = FakeClient(tool_call("run_sql", sql="DELETE FROM customers"))
    result = ask(conn, client, advisor_id=2, question="Clean up old customers")
    assert result["status"] == "blocked"


def test_refusal_becomes_abstain(conn):
    client = FakeClient(SimpleNamespace(stop_reason="refusal", content=[],usage=SimpleNamespace(input_tokens=100, output_tokens=0)))
    result = ask(conn, client, advisor_id=2, question="anything")
    assert result["status"] == "abstained"


def test_prompt_contains_schema_and_question(conn):
    client = FakeClient(tool_call("abstain", reason="x"))
    ask(conn, client, advisor_id=2, question="How much money did I spend last month?")
    prompt = client.calls[0]["messages"][0]["content"]
    assert "customers table" in prompt
    assert "last month's debits" in prompt


def test_national_id_from_model_is_blocked_by_db(conn):
    client = FakeClient(tool_call("run_sql", sql="SELECT name, national_id FROM customers"))
    result = ask(conn, client, advisor_id=2, question="Show IDs")
    assert result["status"] == "blocked"
    assert "national_id" not in str(result.get("rows", ""))


BAD_SQL = "SELECT count(*) AS n FROM customer"     # typo: the table is customers
GOOD_SQL = "SELECT count(*) AS n FROM customers"


def test_retry_fixes_bad_sql(conn):
    client = FakeClient(tool_call("run_sql", sql=BAD_SQL),
                        tool_call("run_sql", sql=GOOD_SQL))
    result = ask(conn, client, advisor_id=2, question="How many customers do I have?")
    assert result["status"] == "ok"
    assert result["rows"] == [{"n": 12}]
    assert result["attempts"] == 2
    # the second call must show Claude the error, tied to its tool call
    feedback = client.calls[1]["messages"][-1]["content"][0]
    assert feedback["type"] == "tool_result"
    assert feedback["tool_use_id"] == "toolu_1"
    assert feedback["is_error"] is True


def test_gives_up_after_max_attempts(conn):
    client = FakeClient(tool_call("run_sql", sql=BAD_SQL))   # wrong every time
    result = ask(conn, client, advisor_id=2, question="How many customers do I have?")
    assert result["status"] == "blocked"
    assert result["attempts"] == 2
    assert len(client.calls) == 2                            # no third call


def test_permission_denied_is_not_retried(conn):
    client = FakeClient(tool_call("run_sql", sql="SELECT name, national_id FROM customers"))
    result = ask(conn, client, advisor_id=2, question="Show IDs")
    assert result["status"] == "blocked"
    assert len(client.calls) == 1                            # stopped after one call

def test_usage_and_latency_are_reported(conn):
    client = FakeClient(tool_call("run_sql", sql=BAD_SQL), tool_call("run_sql", sql=GOOD_SQL))
    result = ask(conn, client, advisor_id=2, question="How many customers do I have?")
    assert result["usage"] == {"input_tokens": 200, "output_tokens": 40}   # two calls added up
    assert result["latency_ms"] >= 0


def test_token_budget_stops_the_loop(conn):
    client = FakeClient(tool_call("run_sql", sql=GOOD_SQL, tokens=(25_000, 10)))
    result = ask(conn, client, advisor_id=2, question="How many customers do I have?")
    assert result["status"] == "blocked"
    assert result["reason"] == "token budget exceeded"
    assert len(client.calls) == 1            # stopped before running SQL or retrying


def test_model_can_be_chosen(conn):
    client = FakeClient(tool_call("abstain", reason="x"))
    ask(conn, client, advisor_id=2, question="q", model="claude-sonnet-5-5")
    assert client.calls[0]["model"] == "claude-sonnet-5-5"