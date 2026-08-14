"""Tests for the validation stage — the core of this repo.

Each test proves one specific, real failure mode is caught and reported
with a readable reason, not a stack trace.
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import pytest

from src.validate import check_required_columns, validate_batch

REQUIRED_COLUMNS = ["member_id", "region_code", "plan_code", "enrolment_date", "date_of_birth", "premium_amount", "status"]


def _good_row(**overrides: object) -> dict:
    row = {
        "member_id": "MDXB0001",
        "region_code": "DXB",
        "plan_code": "GOLD",
        "enrolment_date": "2023-06-01",
        "date_of_birth": "1985-04-15",
        "premium_amount": "120.00",
        "status": "ACTIVE",
    }
    row.update(overrides)
    return row


def test_valid_batch_has_no_failures() -> None:
    df = pd.DataFrame([_good_row(), _good_row(member_id="MDXB0002")])
    valid_df, report = validate_batch(df)
    assert len(valid_df) == 2
    assert report.failures == []
    assert report.valid_rows == 2


def test_missing_column_entirely_is_caught_distinctly() -> None:
    df = pd.DataFrame([_good_row()]).drop(columns=["premium_amount"])
    missing = check_required_columns(df)
    assert missing == ["premium_amount"]

    valid_df, report = validate_batch(df)
    assert len(valid_df) == 0
    assert report.valid_rows == 0
    assert report.failure_counts == {"missing_column": 1}
    assert "premium_amount" in report.failures[0].detail


def test_missing_required_value_is_caught() -> None:
    df = pd.DataFrame([_good_row(status="")])
    valid_df, report = validate_batch(df)
    assert len(valid_df) == 0
    assert report.failure_counts["missing_value"] == 1


def test_malformed_type_is_caught() -> None:
    df = pd.DataFrame([_good_row(premium_amount="not-a-number"), _good_row(member_id="MDXB0002", enrolment_date="never")])
    valid_df, report = validate_batch(df)
    assert len(valid_df) == 0
    assert report.failure_counts["invalid_type"] == 2


def test_negative_premium_is_caught() -> None:
    df = pd.DataFrame([_good_row(premium_amount="-50.00")])
    _, report = validate_batch(df)
    assert report.failure_counts == {"negative_value": 1}


def test_future_enrolment_date_is_out_of_range() -> None:
    future = (date.today() + timedelta(days=30)).isoformat()
    df = pd.DataFrame([_good_row(enrolment_date=future)])
    _, report = validate_batch(df)
    assert report.failure_counts == {"invalid_date_range": 1}


def test_implausible_age_is_out_of_range() -> None:
    df = pd.DataFrame([_good_row(date_of_birth="1850-01-01")])
    _, report = validate_batch(df)
    assert report.failure_counts == {"invalid_date_range": 1}


def test_invalid_region_code_fails_referential_integrity() -> None:
    df = pd.DataFrame([_good_row(region_code="ZZZ")])
    _, report = validate_batch(df)
    assert report.failure_counts == {"invalid_region_code": 1}


def test_invalid_plan_code_fails_referential_integrity() -> None:
    df = pd.DataFrame([_good_row(plan_code="DIAMOND")])
    _, report = validate_batch(df)
    assert report.failure_counts == {"invalid_plan_code": 1}


def test_duplicate_member_id_is_caught() -> None:
    df = pd.DataFrame([_good_row(), _good_row()])
    valid_df, report = validate_batch(df)
    assert len(valid_df) == 0
    assert report.failure_counts == {"duplicate_key": 2}


def test_report_serialises_to_dict_and_file(tmp_path) -> None:
    df = pd.DataFrame([_good_row(region_code="ZZZ")])
    _, report = validate_batch(df)
    payload = report.to_dict()
    assert payload["invalid_rows"] == 1
    out_path = tmp_path / "report.json"
    report.save(out_path)
    assert out_path.exists()


@pytest.mark.parametrize("field", REQUIRED_COLUMNS)
def test_each_required_column_triggers_missing_column_check(field: str) -> None:
    df = pd.DataFrame([_good_row()]).drop(columns=[field])
    missing = check_required_columns(df)
    assert field in missing
