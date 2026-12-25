import os

import anthropic
import pytest

from agent import ask

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"),
                       reason="ANTHROPIC_API_KEY is not set"),
]


def test_live_count_customers(conn):
    result = ask(conn, anthropic.Anthropic(), advisor_id=2,
                 question="How many customers do I have?")
    assert result["status"] == "ok", result
    assert list(result["rows"][0].values()) == [12]   # column name may be n or count