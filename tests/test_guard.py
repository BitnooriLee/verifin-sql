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
        check_sql("SELECT * FROM customers WHERE (")         
        
def test_normal_cte_passes():
    # partner test: 정상 WITH 쿼리는 통과해야 함 (과잉 거부 방지)
    out = check_sql("WITH recent AS (SELECT id FROM customers) SELECT * FROM recent")
    assert "recent" in out


def test_safe_functions_pass():
    # partner test: 자주 쓰는 표준 함수는 통과해야 함
    check_sql(
        "SELECT count(*), sum(amount), date_trunc('month', occurred_at) "
        "FROM transactions"
    )


@pytest.mark.parametrize("sql", [
    "SELECT query_to_xml('SELECT 1', true, true, '')",   # 문자열 속 SQL 실행
    "SELECT lo_import('/etc/passwd')",                                                 # lo_import 로 서버 파일 읽기
])
def test_unknown_function_rejected(sql):
    with pytest.raises(GuardError, match="function"):
        check_sql(sql)


def test_cte_write_rejected_for_the_right_reason():
    # 거부 "이유"까지 확인: 테이블 검사가 아니라 쓰기 검사에서 걸려야 함
    with pytest.raises(GuardError, match="write"):
        check_sql("WITH x AS (DELETE FROM customers RETURNING *) SELECT * FROM x")           # 문법이 깨진 SQL