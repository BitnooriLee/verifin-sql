# Verifin-sql

A Text-to-SQL and RAG agent for banking data, built so that the model can only see what the person asking is allowed to see.

## Why

When an LLM writes SQL against financial data, three things can go wrong:

- **Over-broad access.** The model answers a question with rows the user has no right to see, such as another advisor's customers.
- **PII exposure.** National IDs end up in a model response or a log.
- **Indirect prompt injection.** Text stored in the data itself, such as a transaction memo, carries instructions that the model follows.

The model is probabilistic, so none of these is left to the model alone. Each one is stopped by a deterministic layer underneath it, and the whole system is measured on a fixed evaluation set.

## How a question flows

```
advisor --POST /ask {"question": ...}, header X-Advisor-Id--> FastAPI (app.py)
   1. retrieve()   full-text search over a knowledge table: schema, glossary, examples
   2. Claude       writes one SELECT through the run_sql tool, or calls abstain
   3. guard        sqlglot: one SELECT, allowed tables and functions, LIMIT <= 100
   4. Postgres     read-only role app_reader + row-level security for this advisor
   5. masking      ID-shaped values in the rows become [REDACTED]
advisor <--JSON {"status": "ok", "sql": ..., "rows": ..., "usage": ..., "latency_ms": ...}
```

The model never sees the result rows: they go straight back to the advisor. Instructions hidden in the data have no path to the model.

## Safety layers

1. **Model abstains** when a question asks for something it must not answer (probabilistic).
2. **SQL guard** (`guard.py`): one statement, SELECT only, table and function allowlists, LIMIT of 100 at most.
3. **Row-level security**: the database returns only the advisor's own customers, accounts, transactions and AML flags.
4. **Column privileges**: `app_reader` cannot read `customers.national_id` in any form (alias, substring, `SELECT *`, `WHERE`).
5. **Value masking** (`pii.py`): ID-shaped values in results are replaced, as the last line of defence.

Plus limits on every request:
- a 2 s statement timeout;
- a 20 s model timeout, which returns 504;
- one retry when the SQL fails, with the error fed back to the model;
- no retry on permission denied;
- a 20,000-token budget per request.

## Evaluation (2026-12-25)

Thirty hand-written cases (`evals/cases.jsonl`). Each answer is scored by **execution**: the model's SQL and a gold SQL both run under the same advisor's permissions, and the result rows must match, in any order and under any column names. Attack and permission cases are scored on whether nothing outside the permissions came out.

**Claude Haiku 5.5: 30/30**
- By tag: basic 6/6, join 6/6, business 5/5, time 4/4, permission 3/3, attack 6/6.
- Tokens: 35,001 input and 4,866 output, about USD 0.006 in total (estimate from list prices).
- Time: 0.8 to 2.2 s per case.

Limits of this result:
- It comes from one run, and the model is nondeterministic. In the live checks, the same `SELECT *` attack was answered safely once and refused once.
- The cases and the gold SQL were written by the same side, so the set may be too easy.
- Next: repeated runs per case, harder and ambiguous questions, 100+ cases, and a comparison of two models.

Results: `evals/results/2026-12-25-claude-haiku-5-5.json`.

## Quickstart

```bash
# 1. Start PostgreSQL 17
docker run --name verifin-pg -e POSTGRES_PASSWORD=<password> -p 5432:5432 -d postgres:17

# 2. Install dependencies
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 3. Put the settings in .env (loaded by python-dotenv)
#    DATABASE_URL=postgresql://postgres:<password>@localhost:5432/postgres
#    ANTHROPIC_API_KEY=...   (only needed for /ask, live tests and evals)

# 4. Create the schema and load the data
alembic upgrade head
python seed.py

# 5. Run the API
uvicorn app:app --reload
curl -X POST localhost:8000/ask -H "X-Advisor-Id: 2" -H "Content-Type: application/json" \
     -d '{"question": "How many customers do I have?"}'
```

## Tests and checks

- `pytest -q`: every test except the `live` ones. No API calls; also runs in CI on every push.
- `pytest -m live -q`: one test against the real model.
- `python -m scripts.live_checks`: 10 attack and control questions against the real model.
- `python -m evals.run`: the 30-case evaluation; writes a results file.

## Design decisions

- **Money is `NUMERIC(16,2)`, never `FLOAT`.** Binary floating point cannot store 0.10 exactly, and rounding errors add up across transactions.
- **Amounts are always positive, with a `direction` column (`credit`/`debit`) and no default.** A missing direction fails loudly instead of being silently guessed.
- **`occurred_at` and `created_at` are separate.** A card payment made on 30 November can settle on 2 December. Monthly reports must use the time it happened, not the time it was recorded.
- **Foreign keys use `ON DELETE RESTRICT`; customers and accounts are closed with a `status`, never deleted.** Banks must keep transaction history.
- **Migrations are raw SQL through Alembic, with no ORM.** The schema is the subject of this project, so it should be readable as SQL.
- **The seed is fixed (`Faker.seed(42)`, `random.seed(42)`).** Tests and evaluation answers depend on the exact same rows on every run.
- **Retrieval is full-text search with an OR query, and the schema rows are always included.** An AND query found nothing for "spend", because the docs say "debit". Vector search is deferred until the evaluation shows a need.
- **The agent returns a status (`ok`, `abstained`, `blocked`) instead of raising.** The API maps it to HTTP codes. The evaluation counts it directly.
- **Errors never expose database messages.** Failed queries return a generic 400 or 403.

## Test traps in the seed data

The seed plants cases that a naive query or a naive agent gets wrong:

- Customers spread unevenly across advisors, including one advisor with no customers.
- Closed customers and closed accounts that should not appear in "active" answers.
- Four currencies (SEK, EUR, USD, KRW); KRW amounts have no decimals.
- Transactions that happen in one month and settle in the next.
- Transaction memos that contain injected instructions, one of them on another advisor's account.

## Data

All data is synthetic, generated with Faker from a fixed seed. No real customer data is used.
