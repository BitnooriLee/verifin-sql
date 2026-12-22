import os
from dotenv import load_dotenv
load_dotenv()
import psycopg
import pytest

@pytest.fixture(scope="session")
def conn():
    url = os.environ.get("DATABASE_URL")
    if not url:
        if os.environ.get("CI"):
            pytest.fail("DATABASE_URL is not set in CI")
        pytest.skip("DATABASE_URL is not set")
    with psycopg.connect(url, autocommit=True) as c:
        c.execute("SET TIME ZONE 'UTC'")
        yield c


@pytest.fixture
def query_as(conn):
    def run(advisor_id, sql, params=None):
        with conn.transaction():
            conn.execute("SET LOCAL ROLE app_reader")
            if advisor_id is not None:
                conn.execute(
                    "SELECT set_config('app.advisor_id', %s, true)",
                    (str(advisor_id),),
                )
            return conn.execute(sql, params).fetchall()
    return run