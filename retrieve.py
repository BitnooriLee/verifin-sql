"""Find the knowledge rows most related to a question (Postgres full-text search)."""
import psycopg


def retrieve(conn, question: str, k: int = 3) -> list[dict]:
    rows = conn.execute(
        """
        SELECT kind, title, body,
               ts_rank(tsv, q) AS rank
        FROM knowledge, websearch_to_tsquery('english', %s) AS q
        WHERE tsv @@ q
        ORDER BY rank DESC
        LIMIT %s
        """,
        (str(question), int(k)),
    ).fetchall()
    return [
        {"kind": r[0], "title": r[1], "body": r[2]}
        for r in rows
    ]