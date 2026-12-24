"""Last layer: mask ID-shaped values in query results, whatever SQL produced them."""
import re

MASK = "[REDACTED]"

PATTERNS = [
    re.compile(r"\bTEST-\d{6}\b"),                 # seed's fake national IDs
    re.compile(r"\b(?:\d{2})?\d{6}[-+]\d{4}\b"),   # Swedish personnummer: (YY)YYMMDD-NNNN
]


def mask_value(value):
    if not isinstance(value, str):
        return value                    # numbers, dates, Decimals: leave as they are
    for pattern in PATTERNS:
        value = pattern.sub(MASK, value)
    return value


def mask_rows(rows: list[dict]) -> list[dict]:
    return [{key: mask_value(v) for key, v in row.items()} for row in rows]