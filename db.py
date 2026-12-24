import os
from dotenv import load_dotenv
load_dotenv()

from pii import mask_rows
import psycopg
from psycopg.rows import dict_row

from guard import check_sql

STATEMENT_TIMEOUT = "2s"


def run_query(advisor_id: int, sql: str) -> list[dict]:
    safe_sql = check_sql(sql)          # 1. 가드: 실패하면 GuardError, DB에 가지도 않음

    url = os.environ["DATABASE_URL"]
    with psycopg.connect(url, autocommit=True, row_factory=dict_row) as conn:
        with conn.transaction():       # 2. 아래 SET LOCAL은 이 트랜잭션 안에서만 유효
            conn.execute("SET LOCAL ROLE app_reader")          # 3. app_reader 역할로 전환
            conn.execute(
                "SELECT set_config('app.advisor_id', %s, true)",
                (str(advisor_id),),                # 4. advisor_id를 문자열로
            )
            conn.execute(f"SET LOCAL statement_timeout = '{STATEMENT_TIMEOUT}'")
            return mask_rows(conn.execute(safe_sql).fetchall())