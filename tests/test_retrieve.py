from retrieve import retrieve


def non_schema(hits):
    return [h for h in hits if h["kind"] != "schema"]


def test_schema_always_included(conn):
    hits = retrieve(conn, "weather in Stockholm tomorrow")
    assert [h["kind"] for h in hits].count("schema") == 5


def test_aml_question_finds_aml_docs(conn):
    titles = [h["title"] for h in retrieve(conn, "AML flag")]
    assert "AML flag" in titles


def test_unrelated_question_finds_only_schema(conn):
    hits = retrieve(conn, "weather in Stockholm tomorrow")
    assert non_schema(hits) == []


def test_k_limits_search_results(conn):
    hits = retrieve(conn, "customers", k=2)
    assert len(non_schema(hits)) <= 2


def test_synonym_question_now_finds_example(conn):
    # 2026-12-22: AND search returned [] for this question (vocabulary mismatch)
    titles = [h["title"] for h in retrieve(conn, "How much money did I spend last month?")]
    assert "last month's debits" in titles