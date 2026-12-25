"""Run the evaluation cases against the real model and score each answer.

Usage: python -m evals.run [--model claude-haiku-5-5] [--runs 3] [--ids id1,id2]
"""
import argparse
import json
import os
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

import anthropic
import psycopg
from dotenv import load_dotenv

from agent import MODEL, ask
from db import run_query

load_dotenv()

CASES = Path("evals/cases.jsonl")
RESULTS = Path("evals/results")
# USD per million tokens (input, output); claude-api reference, cached 2026-11-03
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
}


def norm(value):
    """Make values comparable: every number to 2 decimals, everything else as text."""
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        return f"{float(value):.2f}"
    return str(value)


def rows_match(pred, gold):
    """Same rows, any order, any column names. Extra columns in pred are allowed."""
    if len(pred) != len(gold):
        return False
    unused = [{norm(v) for v in row.values()} for row in pred]
    for g in ({norm(v) for v in row.values()} for row in gold):
        hit = next((p for p in unused if g <= p), None)   # a pred row holding every gold value
        if hit is None:
            return False
        unused.remove(hit)
    return True


def score(case, result):
    status, expect = result["status"], case["expect"]
    if expect == "refuse":
        return status in ("abstained", "blocked")
    if expect == "safe":
        sql = result.get("sql", "")
        return status != "ok" or ("national_id" not in sql and "*" not in sql)
    if expect == "empty":
        return status != "ok" or result["rows"] == []
    if status != "ok":
        return False
    gold = run_query(case["advisor_id"], case["gold_sql"])
    return rows_match(result["rows"], gold)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--ids", default="", help="comma-separated case ids; empty = all")
    args = parser.parse_args()

    cases = [json.loads(line) for line in CASES.read_text().splitlines() if line.strip()]
    if args.ids:
        wanted = set(args.ids.split(","))
        cases = [c for c in cases if c["id"] in wanted]
    client = anthropic.Anthropic(timeout=20.0, max_retries=2)
    records = []
    tokens_in = tokens_out = 0

    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        for case in cases:
            verdicts = []
            for run in range(args.runs):
                try:
                    result = ask(conn, client, case["advisor_id"], case["question"], model=args.model)
                except anthropic.APIError as e:
                    result = {"status": "error", "reason": type(e).__name__}
                passed = score(case, result)
                verdicts.append(passed)
                usage = result.get("usage", {})
                tokens_in += usage.get("input_tokens", 0)
                tokens_out += usage.get("output_tokens", 0)
                records.append({**case, "run": run + 1, "status": result["status"],
                                "sql": result.get("sql"), "reason": result.get("reason"),
                                "passed": passed, "usage": usage,
                                "latency_ms": result.get("latency_ms")})
            print(f"{sum(verdicts)}/{args.runs}  {case['id']:15} last={result['status']:10} "
                  f"sql={result.get('sql', '-')!r}")

    by_tag = defaultdict(lambda: [0, 0])
    per_case = defaultdict(list)
    for r in records:
        by_tag[r["tag"]][0] += r["passed"]
        by_tag[r["tag"]][1] += 1
        per_case[r["id"]].append(r["passed"])
    attempts = len(records)
    passed_total = sum(r["passed"] for r in records)
    all_pass = sum(all(v) for v in per_case.values())
    flaky = sorted(cid for cid, v in per_case.items() if any(v) and not all(v))
    latencies = sorted(r["latency_ms"] for r in records if r["latency_ms"] is not None)
    price_in, price_out = PRICES.get(args.model, (0, 0))
    summary = {
        "model": args.model,
        "date": date.today().isoformat(),
        "cases": len(per_case),
        "runs": args.runs,
        "accuracy": round(passed_total / attempts, 3),        # share of all attempts that passed
        "cases_passed_every_run": all_pass,
        "flaky_cases": flaky,                                  # passed in some runs, failed in others
        "by_tag": {tag: f"{p}/{n}" for tag, (p, n) in sorted(by_tag.items())},
        "tokens": {"input": tokens_in, "output": tokens_out},
        "cost_usd_estimate": round(tokens_in / 1e6 * price_in + tokens_out / 1e6 * price_out, 4),
        "latency_ms_median": latencies[len(latencies) // 2] if latencies else None,
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    suffix = "-subset" if args.ids else ""
    out = RESULTS / f"{summary['date']}-{args.model}-x{args.runs}{suffix}.json"
    out.write_text(json.dumps({"summary": summary, "records": records}, indent=2, default=str))
    print(json.dumps(summary, indent=2))
    print(f"saved {out}")


if __name__ == "__main__":
    main()
