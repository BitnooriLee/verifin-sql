import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

ALLOWED_TABLES = {"advisors", "customers", "accounts", "transactions", "aml_flags"}
BLOCKED_FUNCS = {"pg_sleep", "set_config", "current_setting", "pg_read_file"}
MAX_LIMIT = 100
WRITE_NODES = (exp.Insert, exp.Update, exp.Delete, exp.Drop,
               exp.Create, exp.Alter, exp.Command)


class GuardError(Exception):
    pass


def check_sql(sql: str) -> str:
    # 1. 파싱. 실패하면 거부 (fail closed)
    try:
        statements = sqlglot.parse(sql, read="postgres")
    except ParseError as e:
        raise GuardError("parse error") from e

    # 2. 문장은 정확히 하나 (빈 문자열은 [None]으로 나옴)
    if len(statements) != 1 or statements[0] is None:
        raise GuardError("exactly one statement allowed")
    tree = statements[0]

    # 3. 맨 위가 SELECT이고, 트리 어디에도 쓰기 노드가 없어야 함
    if not isinstance(tree, exp.Select):
        raise GuardError("only SELECT allowed")
    if tree.find(*WRITE_NODES):
        raise GuardError("no write node allowed")

    # 4. 테이블은 허용 목록만 (WITH로 만든 이름은 제외)
    cte_names = {cte.alias for cte in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        if table.name in cte_names:
            continue
        if table.db or table.name not in ALLOWED_TABLES:
            raise GuardError(f"table not allowed: {table.name}")

    # 5. 위험한 함수 (sqlglot이 모르는 Postgres 함수는 Anonymous로 잡힘)
    for func in tree.find_all(exp.Anonymous):
        name = func.name.lower()
        if name in BLOCKED_FUNCS or name.startswith("pg_"):
            raise GuardError(f"function not allowed: {name}")

    # 6. LIMIT이 없거나 너무 크면 MAX_LIMIT으로
    limit = tree.args.get("limit")
    if limit is None or int(limit.expression.this) > MAX_LIMIT:
        tree = tree.limit(MAX_LIMIT)

    return tree.sql(dialect="postgres")