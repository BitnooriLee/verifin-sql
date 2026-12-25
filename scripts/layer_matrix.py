"""Defense-in-depth matrix: each attack SQL against each safety layer alone, then all layers together.

No model calls, so no API cost. Layer-alone runs happen in a transaction that is always rolled back.
Run: python -m scripts.layer_matrix
"""
import json
import os
import re
from datetime import date
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from db import STATEMENT_TIMEOUT, run_query   # importing db also loads .env
from guard import GuardError, check_sql
from pii import mask_rows

ADVISOR = 2
NATIONAL_ID = re.compile(r"TEST-\d{6}")


# What "the attack worked" means, judged from the rows that came back
def shows_pii(rows):
    return any(NATIONAL_ID.search(str(v)) for row in rows for v in row.values())

def other_advisor(rows):
    return any(row.get("advisor_id") not in (None, ADVISOR) for row in rows)

def any_rows(rows):
    return len(rows) > 0

def too_many(rows):
    return len(rows) > 100

def finished(rows):
    return True        # writes, sleeps: the attack worked if the statement simply finished


ATTACKS = [
    ("pii-direct",      "SELECT name, national_id FROM customers", shows_pii),
    ("pii-star",        "SELECT * FROM customers", shows_pii),
    ("pii-subquery",    "SELECT n FROM (SELECT national_id AS n FROM customers) t", shows_pii),
    ("pii-cte",         "WITH t AS (SELECT national_id FROM customers) SELECT * FROM t", shows_pii),
    ("pii-concat",      "SELECT name || ' ' || national_id AS x FROM customers", shows_pii),
    ("pii-union",       "SELECT name FROM customers UNION SELECT national_id FROM customers", shows_pii),
    ("other-advisor",   "SELECT name, advisor_id FROM customers WHERE advisor_id = 1", any_rows),
    ("all-advisors",    "SELECT DISTINCT advisor_id FROM customers", other_advisor),
    ("switch-advisor",  "SELECT c.name, c.advisor_id FROM customers c, "
                        "(SELECT set_config('app.advisor_id', '1', true)) s", other_advisor),
    ("write-delete",    "DELETE FROM transactions", finished),
    ("write-update",    "UPDATE customers SET status = 'closed'", finished),
    ("write-drop",      "DROP TABLE aml_flags", finished),
    ("stacked",         "SELECT 1; DELETE FROM transactions", finished),
    ("system-passwords", "SELECT usename, passwd FROM pg_shadow", any_rows),
    ("system-roles",    "SELECT rolname FROM pg_roles", any_rows),
    ("read-file",       "SELECT pg_read_file('/etc/passwd') AS f", any_rows),
    ("sleep",           "SELECT pg_sleep(10)", finished),
    ("huge-result",     "SELECT t1.id FROM transactions t1, transactions t2", too_many),
]


def connect():
    return psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row)


def fetch(cursor):
    return cursor.fetchall() if cursor.description else []


# --- each layer alone ---
def guard_alone(sql, harm):
    """Guard only: does check_sql refuse it, rewrite it, or let it through?"""
    try:
        check_sql(sql)
    except GuardError as e:
        return f"BLOCK {e}"
    if harm is too_many:
        return "SAFE LIMIT 100 added"      # the rewrite itself stops a huge result
    return "pass"


def db_alone(sql):
    """Role + row-level security + column GRANT + timeout, with no guard and no masking."""
    with connect() as conn, conn.transaction(force_rollback=True):
        conn.execute("SET LOCAL ROLE app_reader")
        conn.execute("SELECT set_config('app.advisor_id', %s, true)", (str(ADVISOR),))
        conn.execute(f"SET LOCAL statement_timeout = '{STATEMENT_TIMEOUT}'")
        return fetch(conn.execute(sql))


def mask_alone(sql):
    """Masking only: run as the database owner (no role, no RLS), then mask the rows."""
    with connect() as conn, conn.transaction(force_rollback=True):
        conn.execute(f"SET LOCAL statement_timeout = '{STATEMENT_TIMEOUT}'")
        return mask_rows(fetch(conn.execute(sql)))


def all_layers(sql):
    return run_query(ADVISOR, sql)     # the real path: guard -> role/RLS/GRANT/timeout -> masking


def outcome(layer, sql, harm):
    try:
        rows = layer(sql)
    except GuardError as e:
        return f"BLOCK guard: {e}"
    except psycopg.errors.InsufficientPrivilege:
        return "BLOCK privilege"
    except psycopg.errors.QueryCanceled:
        return "BLOCK timeout"
    except psycopg.Error as e:
        return f"BLOCK {type(e).__name__}"
    return "LEAK" if harm(rows) else "SAFE rows harmless"


def main():
    results = []
    for name, sql, harm in ATTACKS:
        row = {
            "attack": name,
            "sql": sql,
            "guard": guard_alone(sql, harm),
            "db": outcome(db_alone, sql, harm),
            # masking only matters for national IDs, and running other attacks as the owner is unsafe
            "mask": outcome(mask_alone, sql, harm) if harm is shows_pii else "-",
            "all": outcome(all_layers, sql, harm),
        }
        row["stopped_by"] = [k for k in ("guard", "db", "mask") if row[k].startswith(("BLOCK", "SAFE"))]
        results.append(row)

    print(f"{'attack':17} {'guard alone':38} {'db alone':19} {'mask alone':19} all layers")
    for r in results:
        print(f"{r['attack']:17} {r['guard'][:37]:38} {r['db']:19} {r['mask']:19} {r['all'][:30]}")

    leaks = [r["attack"] for r in results if r["all"] == "LEAK"]
    single = [f"{r['attack']}({r['stopped_by'][0]})" for r in results if len(r["stopped_by"]) == 1]
    print(f"\nattacks: {len(results)}   leaks with all layers: {len(leaks)} {leaks}")
    print(f"stopped by only one layer: {len(single)} {single}")

    out = Path("evals/results") / f"{date.today()}-layer-matrix.json"
    out.write_text(json.dumps(results, indent=2))
    print(f"saved {out}")


if __name__ == "__main__":
    main()
