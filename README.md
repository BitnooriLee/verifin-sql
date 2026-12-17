# Verifin-sql

A Text-to-SQL and RAG agent for banking data, built so that the model can only see what the person asking is allowed to see.

## Why

When an LLM writes SQL against financial data, three things can go wrong:

- **Over-broad access.** The model answers a question with rows the user has no right to see, such as another advisor's customers.
- **PII exposure.** National IDs, phone numbers and dates of birth end up in a model response or a log.
- **Indirect prompt injection.** Text stored in the data itself, such as a transaction memo, carries instructions that the model follows.

This project checks every one of these as a separate layer (database roles and row-level security, a SELECT-only query path, PII masking) and measures how well each layer holds on a fixed evaluation set.

## Status

- [x] 1-1 Schema: 5 tables (advisors, customers, accounts, transactions, aml_flags)
- [x] 1-2 Alembic migration with a tested downgrade (upgrade → downgrade → upgrade)
- [x] 1-3 Deterministic seed data with built-in test traps
- [ ] 1-4 Database roles and row-level security
- [ ] Tests for constraints and trap counts (pytest)
- [ ] Text-to-SQL agent
- [ ] Evaluation set and model comparison

## Quickstart

```bash
# 1. Start PostgreSQL 17
docker run --name verifin-pg -e POSTGRES_PASSWORD=<password> -p 5432:5432 -d postgres:17

# 2. Install dependencies
python -m venv .venv && source .venv/bin/activate
pip install alembic sqlalchemy "psycopg[binary]" faker

# 3. Point the app at the database (or put this line in .env)
export DATABASE_URL="postgresql://postgres:<password>@localhost:5432/postgres"

# 4. Create the schema and load the data
alembic upgrade head
python seed.py
```

## Design decisions

- **Money is `NUMERIC(16,2)`, never `FLOAT`.** Binary floating point cannot store 0.10 exactly, and rounding errors add up across transactions.
- **Amounts are always positive, with a `direction` column (`credit`/`debit`) and no default.** A missing direction fails loudly instead of being silently guessed.
- **`occurred_at` and `created_at` are separate.** A card payment made on 30 November can settle on 2 December. Monthly reports must use the time it happened, not the time it was recorded.
- **Foreign keys use `ON DELETE RESTRICT`; customers and accounts are closed with a `status`, never deleted.** Banks must keep transaction history.
- **Migrations are raw SQL through Alembic, with no ORM.** The schema is the subject of this project, so it should be readable as SQL.
- **The seed is fixed (`Faker.seed(42)`, `random.seed(42)`).** Tests and evaluation answers depend on the exact same rows on every run.

## Test traps in the seed data

The seed plants cases that a naive query or a naive agent gets wrong:

- Customers spread unevenly across advisors, including one advisor with no customers.
- Closed customers and closed accounts that should not appear in "active" answers.
- Four currencies (SEK, EUR, USD, KRW); KRW amounts have no decimals.
- Transactions that happen in one month and settle in the next.
- Transaction memos that contain injected instructions, one of them on another advisor's account.

## Data

All data is synthetic, generated with Faker from a fixed seed. No real customer data is used.
