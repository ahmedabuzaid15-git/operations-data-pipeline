"""Tests for the extract stage: date/amount parsing and column mapping."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from src.extract import extract_all, parse_amount, parse_date, read_region_file


def test_parse_date_handles_all_office_formats() -> None:
    assert parse_date("2024-03-05") == date(2024, 3, 5)
    assert parse_date("05/03/2024") == date(2024, 3, 5)
    assert parse_date("05-Mar-2024") == date(2024, 3, 5)


def test_parse_date_returns_none_for_garbage() -> None:
    assert parse_date("not-a-date") is None
    assert parse_date("") is None
    assert parse_date(None) is None


def test_parse_amount_strips_currency_notation() -> None:
    assert parse_amount("£1,234.56") == 1234.56
    assert parse_amount("HKD 9,876.50") == 9876.50
    assert parse_amount("123.45") == 123.45


def test_parse_amount_returns_none_for_garbage() -> None:
    assert parse_amount("n/a") is None
    assert parse_amount("") is None


def test_read_region_file_renames_messy_columns(tmp_path: Path) -> None:
    raw = tmp_path / "lon_enrolments.csv"
    raw.write_text(
        "Member_ID,Region,Plan,Enrolment_Date,DOB,Premium,Status\n"
        "MLON0001,LON,GOLD,01/06/2023,15/04/1985,£120.00, Active \n",
        encoding="utf-8",
    )
    df = read_region_file(raw, "LON")
    assert list(df.columns[:7]) == ["member_id", "region_code", "plan_code", "enrolment_date", "date_of_birth", "premium_amount", "status"]
    assert df.loc[0, "member_id"] == "MLON0001"


def test_extract_all_combines_available_regions(tmp_path: Path) -> None:
    (tmp_path / "dxb_enrolments.csv").write_text(
        "member_id,region_code,plan_code,enrolment_date,date_of_birth,premium_amount,status\n"
        "MDXB0001,DXB,GOLD,2023-06-01,1985-04-15,120.00,ACTIVE\n",
        encoding="utf-8",
    )
    combined = extract_all(tmp_path)
    assert len(combined) == 1
    assert isinstance(combined, pd.DataFrame)
