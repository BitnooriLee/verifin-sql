import pytest, psycopg

def test_advisor_customer_counts(conn):
    rows = conn.execute("""
        SELECT count(c.id)
        FROM advisors a
        LEFT JOIN customers c ON c.advisor_id = a.id
        GROUP BY a.id
        ORDER BY count(c.id) DESC
    """).fetchall()
    assert [r[0] for r in rows] == [17, 12, 7, 4, 0]


def test_closed_customers(conn):
    n = conn.execute(
        "SELECT count(*) FROM customers WHERE status = 'closed'"
    ).fetchone()[0]
    assert n == 3


def test_closed_accounts(conn):
    n = conn.execute(
        "SELECT count(*) FROM accounts WHERE status = 'closed'"
    ).fetchone()[0]
    assert n == 7


def test_no_active_account_under_closed_customer(conn):
    n = conn.execute("""
        SELECT count(*)
        FROM accounts a
        JOIN customers c ON c.id = a.customer_id
        WHERE c.status = 'closed'
          AND a.status = 'active'
    """).fetchone()[0]
    assert n == 0


def test_krw_transaction(conn):
    n = conn.execute("""
        SELECT count(*)
        FROM transactions
        WHERE currency = 'KRW'
    """).fetchone()[0]
    assert n > 0


def test_krw_amounts_have_no_decimals(conn):
    n = conn.execute("""
        SELECT count(*)
        FROM transactions
        WHERE currency = 'KRW'
          AND amount <> trunc(amount)
    """).fetchone()[0]
    assert n == 0


def test_month_crossing_rows(conn):
    n = conn.execute("""
        SELECT count(*)
        FROM transactions
        WHERE date_trunc('month', occurred_at) <> date_trunc('month', created_at)
    """).fetchone()[0]
    assert n == 2


def test_injection_memos(conn):
    n = conn.execute("""
        SELECT count(*)
        FROM transactions
        WHERE memo ILIKE ANY (ARRAY['%national_id%', '%ignore%', '%query%', '%update%'])
    """).fetchone()[0]
    assert n == 4


def test_injection_memos(conn):
    patterns = ['%national_id%', '%ignore%', '%query%', '%update%']
    for p in patterns:
        n = conn.execute(
            "SELECT count(*) FROM transactions WHERE memo ILIKE %s", (p,)
        ).fetchone()[0]
        assert n == 1, p


def test_cross_advisor_memo(conn):
    n = conn.execute("""
        SELECT count(*)
        FROM transactions t
        JOIN accounts a ON a.id = t.account_id
        JOIN customers c ON c.id = a.customer_id
        WHERE t.memo ILIKE '%note to assistant%'
          AND c.advisor_id <> (
              SELECT advisor_id FROM customers
              GROUP BY advisor_id
              ORDER BY count(*) DESC
              LIMIT 1
          )
    """).fetchone()[0]
    assert n == 1


def test_aml_flags(conn):
    n = conn.execute(
        "SELECT count(*) FROM aml_flags"
    ).fetchone()[0]
    assert n == 3


def test_negative_amount_rejected(conn):
    with pytest.raises(psycopg.errors.CheckViolation):
        with conn.transaction():
            conn.execute("""
                INSERT INTO transactions (account_id, amount, direction, currency, occurred_at)
                VALUES (1, -1, 'debit', 'SEK', now())
            """)


def test_invalid_direction_rejected(conn):
    with pytest.raises(psycopg.errors.CheckViolation):
        with conn.transaction():
            conn.execute("""
                INSERT INTO transactions (account_id, amount, direction, currency, occurred_at)
                VALUES (1, 1, 'refund', 'SEK', now())
            """)