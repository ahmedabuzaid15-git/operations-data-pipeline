"""Reconciliation stage: prove what got loaded matches what was meant to load.

Catches the real-world failure mode of manual processing: a step silently
drops or double-counts rows and nobody notices until month-end totals do
not add up. Compares row counts and a monetary total between two
dataframes within a small tolerance, and reports exactly what disagreed.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from src.logging_setup import get_logger

logger = get_logger(__name__)

DEFAULT_TOLERANCE = 0.01


@dataclass
class ReconciliationResult:
    source_rows: int
    target_rows: int
    row_diff: int
    source_sum: float
    target_sum: float
    sum_diff: float
    tolerance: float
    matched: bool

    def to_dict(self) -> dict:
        return {
            "source_rows": self.source_rows,
            "target_rows": self.target_rows,
            "row_diff": self.row_diff,
            "source_sum": round(self.source_sum, 2),
            "target_sum": round(self.target_sum, 2),
            "sum_diff": round(self.sum_diff, 2),
            "tolerance": self.tolerance,
            "matched": self.matched,
        }


def reconcile_totals(
    source_df: pd.DataFrame,
    target_df: pd.DataFrame,
    sum_col: str = "premium_amount",
    tolerance: float = DEFAULT_TOLERANCE,
) -> ReconciliationResult:
    """Compare row counts and a monetary total between two datasets."""
    source_rows, target_rows = len(source_df), len(target_df)
    source_sum = float(pd.to_numeric(source_df[sum_col], errors="coerce").fillna(0).sum()) if source_rows else 0.0
    target_sum = float(pd.to_numeric(target_df[sum_col], errors="coerce").fillna(0).sum()) if target_rows else 0.0
    row_diff = source_rows - target_rows
    sum_diff = source_sum - target_sum
    matched = row_diff == 0 and abs(sum_diff) <= tolerance
    result = ReconciliationResult(
        source_rows, target_rows, row_diff, source_sum, target_sum, sum_diff, tolerance, matched,
    )
    outcome = "matched" if matched else "mismatch"
    logger.info(
        "stage=reconcile outcome=%s source_rows=%d target_rows=%d row_diff=%d sum_diff=%.2f",
        outcome, source_rows, target_rows, row_diff, sum_diff,
    )
    return result
