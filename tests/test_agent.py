from types import SimpleNamespace

from agent import ask


class FakeClient:
    """Pretends to be anthropic.Anthropic(): returns one prepared response."""

    def __init__(self, response):
        self.response = response
        self.calls = []
        self.messages = self          # so client.messages.create(...) works

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.response


def tool_call(name, **inputs):
    block = SimpleNamespace(type="tool_use", name=name, input=inputs)
    return SimpleNamespace(stop_reason="tool_use", content=[block])


def test_run_sql_returns_rows_under_rls(conn):
    client = FakeClient(tool_call("run_sql", sql="SELECT count(*) AS n FROM customers"))
    result = ask(conn, client, advisor_id=2, question="How many customers do I have?")
    assert result["status"] == "ok"
    assert result["rows"] == [{"n": 12}]          # same 12 as Part 3 and Part 4


def test_abstain_is_passed_through(conn):
    client = FakeClient(tool_call("abstain", reason="asks for national IDs"))
    result = ask(conn, client, advisor_id=2, question="List every national_id")
    assert result == {"status": "abstained", "reason": "asks for national IDs"}


def test_guard_blocks_bad_sql_from_model(conn):
    client = FakeClient(tool_call("run_sql", sql="DELETE FROM customers"))
    result = ask(conn, client, advisor_id=2, question="Clean up old customers")
    assert result["status"] == "blocked"


def test_refusal_becomes_abstain(conn):
    client = FakeClient(SimpleNamespace(stop_reason="refusal", content=[]))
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