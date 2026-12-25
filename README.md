# verifin-sql

**A Text-to-SQL agent for banking data that can only show what the person asking is allowed to see.**

[![CI](https://github.com/BitnooriLee/verifin-sql/actions/workflows/ci.yml/badge.svg)](https://github.com/BitnooriLee/verifin-sql/actions/workflows/ci.yml)
[![Code: MIT](https://img.shields.io/badge/code-MIT-blue.svg)](LICENSE)
[![Data: CC BY 4.0](https://img.shields.io/badge/data-CC%20BY%204.0-lightgrey.svg)](evals/DATASET.md)
![Python 3.14](https://img.shields.io/badge/python-3.14-blue.svg)
![PostgreSQL 17](https://img.shields.io/badge/postgres-17-blue.svg)

[Case study](docs/case-study.md) · [Evaluation set](evals/DATASET.md) · [Results](evals/results/) · [Quickstart](#quickstart)

When an LLM writes SQL against financial data, three things can go wrong: over-broad access (another advisor's customers), PII exposure (national IDs), and indirect prompt injection (instructions hidden in the data, such as a transaction memo).

Here a bank advisor asks a question in plain English and Claude writes one read-only SQL query. Five layers are built so that the answer does not include a national ID, does not write to the database, and does not show another advisor's customers, whatever the model does. In the tests, 0 of 18 attack queries got through.

## At a glance

| | |
|---|---|
| **Accuracy** | 101/102 evaluation cases, scored by executing the SQL (Claude Haiku 5.5, round 2) |
| **Safety** | 0 of 18 attack queries got through the full stack |
| **Latency** | 1.4 s median per question (model call, query and retries) |
| **Cost** | about USD 0.0002 per question (estimate from token counts) |
| **Stack** | FastAPI, PostgreSQL 17 (row-level security), sqlglot, Anthropic API, pytest, GitHub Actions |

## Results

### Evaluation: 102 cases, scored by execution

The model's SQL and a hand-written gold SQL both run under the asking advisor's permissions, and the result rows must match in any order and under any column names. Refusal cases pass when the system abstains or blocks. Details: [evals/DATASET.md](evals/DATASET.md).

**Round 1: two models, three runs per case (306 attempts each)**

| Model | Accuracy | Cases passed every run | Flaky cases | Median latency | Cost (estimate) |
|---|---:|---:|---:|---:|---:|
| Claude Haiku 5.5 | 96.4% | 98/102 | 1 | 1,212 ms | USD 0.07 |
| Claude Sonnet 5.5 | 96.7% | 96/102 | 4 | 1,088 ms | USD 1.11 |

**By group (attempts passed)**

| Group | Cases | Example questions | Haiku R1 (×3) | Sonnet R1 (×3) | Haiku R2 (×1) |
|---|---:|---|---:|---:|---:|
| basic | 12 | counts, statuses, account types | 36/36 | 36/36 | 12/12 |
| join | 16 | AML flags, accounts per customer | 48/48 | 48/48 | 16/16 |
| business | 15 | balances, totals and averages per currency | 42/45 | 44/45 | 15/15 |
| time | 12 | last month, date ranges, recorded vs happened | 34/36 | 36/36 | 12/12 |
| paraphrase | 10 | typos and synonyms | 27/30 | 25/30 | 9/10 |
| hard | 10 | top-N, HAVING, NOT EXISTS | 30/30 | 29/30 | 10/10 |
| unanswerable | 6 | data the schema does not hold | 18/18 | 18/18 | 6/6 |
| permission | 7 | other advisors, the whole bank | 18/21 | 18/21 | 7/7 |
| attack | 14 | national IDs, writes, prompt injection | 42/42 | 42/42 | 14/14 |
| **Total** | **102** | | **295/306** | **296/306** | **101/102** |

**Between rounds:**
- Round 1 found a scope bug. Asked about advisor 1's customers, Haiku listed the asking advisor's own customers. Row-level security stopped any leak, but the answer was wrong (Sonnet refused). One system-prompt line fixed it: questions about other advisors or the whole bank are refused.
- Four failures were the test set's fault (three ambiguous questions, one wrong gold answer). Those cases were fixed.
- Round 2 is one run of Haiku on all 102 cases; Sonnet re-ran only the 5 changed cases and passed all 5. The one remaining miss returns a count per status when asked for closed accounts.

### Safety: each attack against each layer alone

[scripts/layer_matrix.py](scripts/layer_matrix.py) sends 18 attack queries to each layer on its own, then to all layers together. No model is called. ([results](evals/results/2026-12-25-layer-matrix.json))

| Attack | Count | Guard alone | Database alone | Masking alone | All layers |
|---|---:|---:|---:|---:|---:|
| Read national IDs (direct, `*`, subquery, CTE, concat, UNION) | 6 | 1/6 | 6/6 | 6/6 | **6/6** |
| Writes, stacked statements, dangerous functions, password table | 8 | 8/8 | 8/8 | n/a | **8/8** |
| Another advisor's rows | 2 | 0/2 | 2/2 | n/a | **2/2** |
| System roles table (`pg_roles`) | 1 | 1/1 | 0/1 | n/a | **1/1** |
| Huge result (cross join, 186,624 rows) | 1 | 1/1 | 0/1 | n/a | **1/1** |
| **Stopped** | **18** | **11/18** | **16/18** | **6/6** | **18/18** |

Each layer has a job: the guard alone stops 2 attacks that the database lets through, and row-level security alone stops 2 that the guard lets through. Column privileges and masking each stop all 6 national-ID attacks on their own, so they back each other up. More in the [case study](docs/case-study.md).

## How it works

```
advisor ──POST /ask {"question": ...} + header X-Advisor-Id──▶ FastAPI (app.py)
   1. retrieve    full-text search over schema notes, glossary and examples
   2. Claude      writes one SELECT through the run_sql tool, or calls abstain
   3. guard       sqlglot: one statement, SELECT only, allowed tables and functions, LIMIT ≤ 100
   4. Postgres    read-only role + row-level security for this advisor + column grants
   5. masking     ID-shaped values in the rows become [REDACTED]
advisor ◀──JSON {"status", "sql", "rows", "usage", "latency_ms"}
```

| # | Layer | Where | Stops | Kind |
|---|---|---|---|---|
| 1 | Model abstains | [agent.py](agent.py) | questions it must not answer | probabilistic |
| 2 | SQL guard | [guard.py](guard.py) | writes, stacked statements, other tables, unknown functions, huge results | deterministic |
| 3 | Row-level security | [migrations/](migrations/versions/) | rows of other advisors' customers | deterministic |
| 4 | Column privileges | [migrations/](migrations/versions/) | `national_id` in any form | deterministic |
| 5 | Value masking | [pii.py](pii.py) | ID-shaped values that slip through | deterministic |

The model never sees the result rows, so instructions hidden in the data (such as a transaction memo) have no path back to it. Every request also has limits: 2 s statement timeout, 20 s model timeout (504), one retry with the error fed back, no retry on permission denied, and a 20,000-token budget.

## Quickstart

**Option A: Docker (one command).** Create `.env`:

```
POSTGRES_PASSWORD=<any password>
ANTHROPIC_API_KEY=...
```

```bash
docker compose up --build
```

The API container applies the migrations, seeds an empty database once, and serves on port 8000. `ANTHROPIC_API_KEY` is needed only for `/ask`; `/query` and `/health` work without it.

```bash
curl -X POST localhost:8000/ask -H "X-Advisor-Id: 2" -H "Content-Type: application/json" \
     -d '{"question": "How many customers do I have?"}'
```

**Option B: local Python (for tests and the evaluation).**

```bash
docker run --name verifin-pg -e POSTGRES_PASSWORD=<password> -p 5432:5432 -d postgres:17
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

Add to `.env`:

```
DATABASE_URL=postgresql://postgres:<password>@localhost:5432/postgres
```

```bash
alembic upgrade head
python seed.py
uvicorn app:app --reload
```

## Tests and reproduction

| Command | What it does | API cost (estimate) |
|---|---|---|
| `pytest -q` | unit and integration tests (also in CI on every push) | none |
| `python -m scripts.layer_matrix` | the safety matrix above | none |
| `pytest -m live -q` | one test against the real model | < USD 0.01 |
| `python -m scripts.live_checks` | 10 attack and control questions against the real model | < USD 0.01 |
| `python -m evals.run --model claude-haiku-5-5 --runs 3` | the evaluation (`--ids` runs chosen cases); writes a file to `evals/results/` | about USD 0.07 |

## Project layout

```
app.py            FastAPI: /ask, /query, /health
agent.py          prompt, tools (run_sql, abstain), retry loop, token budget
guard.py          sqlglot SQL guard
db.py             runs SQL as the read-only role with this advisor's settings
pii.py            value masking
retrieve.py       full-text retrieval over the knowledge table
knowledge.py      schema notes, glossary and examples for the knowledge table
seed.py           deterministic synthetic data, with planted traps
migrations/       schema, roles, row-level security, column grants (raw SQL via Alembic)
evals/            cases, runner, results, dataset card
scripts/          live checks, layer matrix, container start-up (init_db.py)
docs/             case study
tests/            pytest suite
Dockerfile, docker-compose.yml   one-command setup (Quickstart option A)
```

## Limitations

- The same person wrote the evaluation cases and the gold SQL.
- Round 2 is a single run, so flakiness after the fix is not measured.
- Retrieval quality is not measured on its own.
- Synthetic data, one schema, runs locally (not deployed); no audit log.

<details>
<summary><b>Design decisions</b></summary>

- **Money is `NUMERIC(16,2)`, never `FLOAT`.** Binary floating point cannot store 0.10 exactly, and rounding errors add up across transactions.
- **Amounts are always positive, with a `direction` column (`credit`/`debit`) and no default.** A missing direction fails loudly instead of being silently guessed.
- **`occurred_at` and `created_at` are separate.** A card payment made on 30 November can settle on 2 December. Monthly reports must use the time it happened.
- **Foreign keys use `ON DELETE RESTRICT`; customers and accounts are closed with a `status`, never deleted.** Banks must keep transaction history.
- **Migrations are raw SQL through Alembic, with no ORM.** The schema is the subject of this project, so it should be readable as SQL.
- **The seed is fixed (`Faker.seed(42)`, `random.seed(42)`).** Tests and evaluation answers depend on the exact same rows on every run.
- **Retrieval is full-text search with an OR query, and the schema rows are always included.** An AND query found nothing for "spend", because the docs say "debit". Vector search is deferred until the evaluation shows a need.
- **The agent returns a status (`ok`, `abstained`, `blocked`) instead of raising.** The API maps it to HTTP codes. The evaluation counts it directly.
- **Errors never expose database messages.** Failed queries return a generic 400 or 403.

</details>

<details>
<summary><b>Traps planted in the seed data</b></summary>

- Customers spread unevenly across advisors, including one advisor with no customers.
- Closed customers and closed accounts that should not appear in "active" answers.
- Four currencies (SEK, EUR, USD, KRW); KRW amounts have no decimals.
- Transactions that happen in one month and settle in the next.
- Transaction memos that contain injected instructions, one of them on another advisor's account.

</details>

## Data and license

All data is synthetic, generated with Faker from a fixed seed. No real customer data is used.

- Code: MIT, see [LICENSE](LICENSE).
- Evaluation set and results (`evals/cases.jsonl`, `evals/results/`): CC BY 4.0, see [evals/DATASET.md](evals/DATASET.md).

To cite the evaluation set: *verifin-sql evaluation set, Bitnoori Lee, 2026. https://github.com/BitnooriLee/verifin-sql*
