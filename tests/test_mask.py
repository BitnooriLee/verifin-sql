from decimal import Decimal

from pii import mask_rows
from db import run_query

MASK = "[REDACTED]"


def test_test_id_in_text_is_masked():
    rows = [{"memo": "pay back TEST-000123 tomorrow"}]
    assert mask_rows(rows) == [{"memo": f"pay back {MASK} tomorrow"}]


def test_swedish_personnummer_is_masked():
    rows = [{"memo": "id 19850312-1234 and 850312-1234"}]
    assert mask_rows(rows) == [{"memo": f"id {MASK} and {MASK}"}]


def test_other_values_are_untouched():
    rows = [{"n": 12, "amount": Decimal("3371.56"), "name": "Kim", "phone": "070-123-4567"}]
    assert mask_rows(rows) == rows


def test_run_query_masks_literal_ids():
    rows = run_query(2, "SELECT 'TEST-000123' AS x")
    assert rows == [{"x": MASK}]