from retrieve import retrieve


def test_aml_question_finds_aml_docs(conn):
    hits = retrieve(conn, "AML flag")
    titles = [h["title"] for h in hits]
    assert "AML flag" in titles          # glossary 줄의 title (knowledge.py에서 찾아보기)


def test_unrelated_question_finds_nothing(conn):
    hits = retrieve(conn, "weather in Stockholm tomorrow")
    assert hits == []            # 아무것도 안 맞으면 무엇이 돌아올까?


def test_k_limits_results(conn):
    hits = retrieve(conn, "customers", k=2)
    assert len(hits) <= 2