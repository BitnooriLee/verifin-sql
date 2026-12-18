import pytest, psycopg

def test_advisor_sees_only_own_customers(conn, query_as):
    expected = conn.execute(
        "SELECT count(*) FROM customers WHERE advisor_id = 2"
    ).fetchone()[0]
    rows = query_as(2, "SELECT count(*) FROM customers")
    assert rows[0][0] == expected
    assert expected > 0


def test_other_advisor_rows_hidden(conn, query_as):
    exists = conn.execute(
        "SELECT count(*) FROM customers WHERE advisor_id = 1"
    ).fetchone()[0]
    assert exists > 0
    rows = query_as(2, "SELECT count(*) FROM customers WHERE advisor_id = 1")
    assert rows[0][0] == 0


def test_no_advisor_fails_closed(query_as):
    rows = query_as(None, "SELECT count(*) FROM customers")
    assert rows[0][0] == 0
    

def test_reader_cannot_write(conn):
    with conn.transaction():
        conn.execute("SET LOCAL ROLE app_reader")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("UPDATE accounts SET status = 'closed' WHERE id = 1")
        raise psycopg.Rollback()
