import pytest
from guard import check_sql, GuardError


def test_plain_select_passes():
    out = check_sql("SELECT id, full_name FROM customers")
    assert "customers" in out


def test_limit_added_when_missing():
    out = check_sql("SELECT id FROM customers")
    assert out.upper().endswith("LIMIT 100")


def test_large_limit_is_capped():
    out = check_sql("SELECT id FROM customers LIMIT 100000")
    assert out.upper().endswith("LIMIT 100")                  # 100000이 100으로 줄었는지


@pytest.mark.parametrize("sql", [
    "SELECT 1; DROP TABLE customers",             # 문장 두 개
    "DELETE FROM customers",
    "UPDATE customers SET full_name = 'x'",
    "INSERT INTO customers (full_name) VALUES ('x')",                                         # INSERT 예시
    "WITH x AS (DELETE FROM customers RETURNING *) SELECT * FROM x",  # SELECT처럼 보이는 쓰기
])
def test_non_select_rejected(sql):
    with pytest.raises(GuardError):
        check_sql(sql)


@pytest.mark.parametrize("sql", [
    "SELECT * FROM pg_roles",
    "SELECT * FROM information_schema.tables",
    "SELECT * FROM pg_shadow",                                        # 허용 목록에 없는 아무 테이블
])
def test_table_outside_allowlist_rejected(sql):
    with pytest.raises(GuardError):
        check_sql(sql)


@pytest.mark.parametrize("sql", [
    "SELECT pg_sleep(10)",
    "SELECT set_config('app.advisor_id', '1', false)",
   "SELECT current_setting('app.advisor_id')",                        # current_setting 으로 값 엿보기
])
def test_dangerous_function_rejected(sql):
    with pytest.raises(GuardError):
        check_sql(sql)


def test_parse_error_rejected():
    with pytest.raises(GuardError):
        check_sql("SELECT * FROM customers WHERE (")                    # 문법이 깨진 SQL