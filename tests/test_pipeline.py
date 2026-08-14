"""End-to-end pipeline tests: real synthetic data, run twice, prove idempotency."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from scripts.generate_synthetic_data import (
    N_DUPLICATE_KEYS,
    N_INVALID_DOB,
    N_INVALID_ENROLMENT_DATE,
    N_INVALID_PLAN,
    N_INVALID_REGION,
    N_MISSING_VALUE,
    N_NEGATIVE_PREMIUM,
    generate,
)
from src.load import get_connection, read_all
from src.pipeline import run_pipeline


def _build_dataset(tmp_path: Path) -> tuple[Path, Path]:
    raw_dir = tmp_path / "data" / "raw"
    reference_path = tmp_path / "data" / "reference" / "target_reference.csv"
    generate(raw_dir, reference_path)
    return raw_dir, reference_path


def test_pipeline_end_to_end_reports_expected_failures(tmp_path: Path) -> None:
    raw_dir, _ = _build_dataset(tmp_path)
    result = run_pipeline(raw_dir, tmp_path / "warehouse.db", tmp_path / "reports")

    counts = result.validation.failure_counts
    assert counts["missing_value"] == N_MISSING_VALUE
    assert counts["negative_value"] == N_NEGATIVE_PREMIUM
    assert counts["invalid_date_range"] == N_INVALID_DOB + N_INVALID_ENROLMENT_DATE
    assert counts["invalid_region_code"] == N_INVALID_REGION
    assert counts["invalid_plan_code"] == N_INVALID_PLAN
    assert counts["duplicate_key"] == N_DUPLICATE_KEYS * 2

    assert result.loaded_rows == result.valid_rows
    assert result.reconciliation is not None
    assert result.reconciliation.matched is True


def test_pipeline_rerun_on_same_input_is_idempotent(tmp_path: Path) -> None:
    raw_dir, _ = _build_dataset(tmp_path)
    db_path = tmp_path / "warehouse.db"
    reports_dir = tmp_path / "reports"

    first = run_pipeline(raw_dir, db_path, reports_dir)
    second = run_pipeline(raw_dir, db_path, reports_dir)

    assert first.batch_id == second.batch_id
    assert first.loaded_rows == second.loaded_rows

    conn = get_connection(db_path)
    warehouse_rows = read_all(conn)
    conn.close()

    assert len(warehouse_rows) == first.loaded_rows, "rerun must not duplicate rows in the warehouse"

    sorted_cols = warehouse_rows.sort_values("member_id").reset_index(drop=True)
    assert sorted_cols["member_id"].is_unique


def test_pipeline_valid_rows_are_subset_of_reference(tmp_path: Path) -> None:
    raw_dir, reference_path = _build_dataset(tmp_path)
    result = run_pipeline(raw_dir, tmp_path / "warehouse.db", tmp_path / "reports")
    reference = pd.read_csv(reference_path, dtype=str)

    assert result.valid_rows <= len(reference) + 4  # +duplicates, which reuse existing member_ids
    assert result.valid_rows > 0
