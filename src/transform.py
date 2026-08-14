"""Transform stage: normalise validated rows into clean, typed storage form.

Runs only on rows that already passed validation, so parsing here is not
expected to fail. Its job is formatting, not gatekeeping: consistent ISO
dates, numeric premiums, upper-cased codes, and the batch/audit columns the
load stage needs for idempotent writes.
"""

from __future__ import annotations

import pandas as pd

from src.extract import parse_amount, parse_date
from src.logging_setup import get_logger

logger = get_logger(__name__)

OUTPUT_COLUMNS = [
    "member_id",
    "region_code",
    "plan_code",
    "enrolment_date",
    "date_of_birth",
    "premium_amount",
    "status",
    "batch_id",
]


def transform_batch(df: pd.DataFrame, batch_id: str) -> pd.DataFrame:
    """Produce a clean, typed dataframe ready for loading."""
    if df.empty:
        return pd.DataFrame(columns=OUTPUT_COLUMNS)

    out = pd.DataFrame(index=df.index)
    out["member_id"] = df["member_id"].astype(str).str.strip().str.upper()
    out["region_code"] = df["region_code"].astype(str).str.strip().str.upper()
    out["plan_code"] = df["plan_code"].astype(str).str.strip().str.upper()
    out["enrolment_date"] = df["enrolment_date"].apply(parse_date).astype(str)
    out["date_of_birth"] = df["date_of_birth"].apply(parse_date).astype(str)
    out["premium_amount"] = df["premium_amount"].apply(parse_amount).round(2)
    out["status"] = df["status"].astype(str).str.strip().str.upper()
    out["batch_id"] = batch_id
    out = out.reset_index(drop=True)
    logger.info("stage=transform outcome=complete rows=%d batch_id=%s", len(out), batch_id)
    return out
