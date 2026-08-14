"""Tests for the load stage, including idempotent re-loads of one batch."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.load import get_connection, load_batch, read_all, read_batch


def _batch(batch_id: str, suffix: str = "") -> pd.DataFrame:
    return pd.DataFrame([
        {
            "member_id": f"MDXB000{suffix}1",
            "region_code": "DXB",
            "plan_code": "GOLD",
            "enrolment_date": "2023-06-01",
            "date_of_birth": "1985-04-15",
            "premium_amount": 120.0,
            "status": "ACTIVE",
            "batch_id": batch_id,
        },
        {
            "member_id": f"MDXB000{suffix}2",
            "region_code": "DXB",
            "plan_code": "SILVER",
            "enrolment_date": "2023-07-01",
            "date_of_birth": "1990-01-20",
            "premium_amount": 80.0,
            "status": "ACTIVE",
            "batch_id": batch_id,
        },
    ])


def test_load_batch_writes_rows(tmp_path: Path) -> None:
    conn = get_connection(tmp_path / "warehouse.db")
    loaded = load_batch(conn, _batch("batch1"), "batch1")
    assert loaded == 2
    assert len(read_all(conn)) == 2
    conn.close()


def test_load_batch_is_idempotent_on_rerun(tmp_path: Path) -> None:
    db_path = tmp_path / "warehouse.db"
    conn = get_connection(db_path)
    load_batch(conn, _batch("batch1"), "batch1")
    first = read_batch(conn, "batch1").sort_values("member_id").reset_index(drop=True)

    load_batch(conn, _batch("batch1"), "batch1")
    second = read_batch(conn, "batch1").sort_values("member_id").reset_index(drop=True)

    assert len(read_all(conn)) == 2, "second run must not duplicate rows"
    pd.testing.assert_frame_equal(first, second)
    conn.close()


def test_load_batch_does_not_touch_other_batches(tmp_path: Path) -> None:
    conn = get_connection(tmp_path / "warehouse.db")
    load_batch(conn, _batch("batch1"), "batch1")
    load_batch(conn, _batch("batch2", suffix="9"), "batch2")
    assert len(read_all(conn)) == 4
    load_batch(conn, _batch("batch1"), "batch1")
    assert len(read_all(conn)) == 4
    conn.close()
