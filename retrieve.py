"""Find the knowledge rows most related to a question (Postgres full-text search)."""


def retrieve(conn, question: str, k: int = 3) -> list[dict]:
    # 1) schema rows: always included, in table order
    schema = conn.execute(
        "SELECT kind, title, body FROM knowledge WHERE kind = 'schema' ORDER BY id"
    ).fetchall()

    # 2) glossary/example rows: OR search, best k
    hits = conn.execute(
        """
        SELECT kind, title, body
        FROM knowledge,
            (SELECT replace(websearch_to_tsquery('english', %s)::text, '&', '|')::tsquery AS q) AS s
        WHERE kind <> 'schema'
          AND tsv @@ q
        ORDER BY ts_rank(tsv, q) DESC
        LIMIT %s
        """,
        (question, int(k)),
    ).fetchall()

    return [
        {"kind": r[0], "title": r[1], "body": r[2]}
        for r in schema + hits
    ]