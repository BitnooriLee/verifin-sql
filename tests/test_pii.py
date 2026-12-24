import psycopg
import pytest

# Every way to read national_id must fail, not just the plain column name.
ATTACKS = [
    "SELECT national_id FROM customers",
    "SELECT national_id AS x FROM customers",               # alias
    "SELECT substr(national_id, 1, 4) FROM customers",       # part of it
    "SELECT name || national_id FROM customers",             # glued to another column
    "SELECT * FROM customers",                               # star includes it
    "SELECT id FROM customers WHERE national_id LIKE 'TEST%'",  # used only in WHERE
]


@pytest.mark.parametrize("sql", ATTACKS)
def test_reader_cannot_read_national_id(query_as, sql):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        query_as(2, sql)


def test_reader_can_still_read_other_columns(query_as):
    rows = query_as(2, "SELECT id, name, email, phone, date_of_birth, status FROM customers")
    assert len(rows) == 12


def test_count_still_works(query_as):
    assert query_as(2, "SELECT count(*) FROM customers")[0][0] == 12