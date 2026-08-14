"""Tests for the transform stage: normalisation of already-valid rows."""

from __future__ import annotations

import pandas as pd

from src.transform import transform_batch


def test_transform_normalises_case_and_formats() -> None:
    df = pd.DataFrame([
        {
            "member_id": " mlon0001 ",
            "region_code": "lon",
            "plan_code": "gold",
            "enrolment_date": "01/06/2023",
            "date_of_birth": "15/04/1985",
            "premium_amount": "£120.00",
            "status": " active ",
        }
    ])
    out = transform_batch(df, batch_id="abc123")
    assert out.loc[0, "member_id"] == "MLON0001"
    assert out.loc[0, "region_code"] == "LON"
    assert out.loc[0, "enrolment_date"] == "2023-06-01"
    assert out.loc[0, "date_of_birth"] == "1985-04-15"
    assert out.loc[0, "premium_amount"] == 120.00
    assert out.loc[0, "status"] == "ACTIVE"
    assert out.loc[0, "batch_id"] == "abc123"


def test_transform_empty_input_returns_empty_frame() -> None:
    out = transform_batch(pd.DataFrame(columns=["member_id"]), batch_id="abc123")
    assert out.empty
