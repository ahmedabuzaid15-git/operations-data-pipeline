"""Tests for the reconciliation stage, including a deliberate mismatch."""

from __future__ import annotations

import pandas as pd

from src.reconcile import reconcile_totals


def test_reconcile_matches_when_totals_agree() -> None:
    source = pd.DataFrame({"premium_amount": [100.0, 200.0, 300.0]})
    target = pd.DataFrame({"premium_amount": [100.0, 200.0, 300.0]})
    result = reconcile_totals(source, target)
    assert result.matched is True
    assert result.row_diff == 0
    assert result.sum_diff == 0.0


def test_reconcile_tolerates_float_rounding() -> None:
    source = pd.DataFrame({"premium_amount": [100.001, 200.0]})
    target = pd.DataFrame({"premium_amount": [100.0, 200.0]})
    result = reconcile_totals(source, target, tolerance=0.01)
    assert result.matched is True


def test_reconcile_catches_row_count_mismatch() -> None:
    source = pd.DataFrame({"premium_amount": [100.0, 200.0, 300.0]})
    target = pd.DataFrame({"premium_amount": [100.0, 200.0]})
    result = reconcile_totals(source, target)
    assert result.matched is False
    assert result.row_diff == 1
    assert result.source_rows == 3
    assert result.target_rows == 2


def test_reconcile_catches_sum_mismatch_with_equal_row_counts() -> None:
    source = pd.DataFrame({"premium_amount": [100.0, 200.0]})
    target = pd.DataFrame({"premium_amount": [100.0, 150.0]})
    result = reconcile_totals(source, target)
    assert result.matched is False
    assert result.row_diff == 0
    assert result.sum_diff == 50.0


def test_reconcile_result_serialises_to_dict() -> None:
    source = pd.DataFrame({"premium_amount": [100.0]})
    target = pd.DataFrame({"premium_amount": [90.0]})
    payload = reconcile_totals(source, target).to_dict()
    assert payload["matched"] is False
    assert payload["sum_diff"] == 10.0
