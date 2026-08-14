"""Validation stage: the actual point of this pipeline.

Manual processing let a malformed row, a duplicate submission, or a plan
code that did not exist flow straight through and get discovered weeks
later. This is the gate: every row is classified valid/invalid with a
specific, readable reason. Bad data is an expected input, not an exception.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

import pandas as pd

from src.extract import CANONICAL_COLUMNS, parse_amount, parse_date
from src.logging_setup import get_logger

logger = get_logger(__name__)

VALID_REGIONS = {"DXB", "LON", "HKG", "MIA", "SGP"}
VALID_PLANS = {"BRONZE", "SILVER", "GOLD", "PLATINUM"}
MIN_ENROLMENT_DATE = date(2015, 1, 1)
MAX_AGE_YEARS = 120
REQUIRED_FIELDS = (
    "member_id", "region_code", "plan_code",
    "enrolment_date", "date_of_birth", "premium_amount", "status",
)


@dataclass
class ValidationFailure:
    row_index: int
    member_id: str | None
    check: str
    detail: str


@dataclass
class ValidationReport:
    total_rows: int
    valid_rows: int
    failures: list[ValidationFailure] = field(default_factory=list)

    @property
    def failure_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for failure in self.failures:
            counts[failure.check] = counts.get(failure.check, 0) + 1
        return counts

    def to_dict(self) -> dict:
        invalid_rows = len({f.row_index for f in self.failures})
        return {
            "total_rows": self.total_rows,
            "valid_rows": self.valid_rows,
            "invalid_rows": invalid_rows,
            "failure_counts": self.failure_counts,
            "failures": [asdict(f) for f in self.failures],
        }

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2, default=str), encoding="utf-8")


def check_required_columns(df: pd.DataFrame) -> list[str]:
    """Return canonical columns missing from an extracted batch."""
    return [col for col in CANONICAL_COLUMNS if col not in df.columns]


def _age_years(dob: date, as_of: date) -> float:
    return (as_of - dob).days / 365.25


def validate_batch(df: pd.DataFrame, as_of: date | None = None) -> tuple[pd.DataFrame, ValidationReport]:
    """Validate an extracted batch and split it into valid rows plus a failure report.

    Checks: schema, missing values, type parsing, range (date window,
    age, non-negative premium), referential integrity (region/plan codes),
    and duplicate member_id detection across the batch.
    """
    as_of = as_of or date.today()
    total_rows = len(df)
    missing_columns = check_required_columns(df)
    if missing_columns:
        detail = f"required columns absent from input: {missing_columns}"
        failure = ValidationFailure(-1, None, "missing_column", detail)
        report = ValidationReport(total_rows=total_rows, valid_rows=0, failures=[failure])
        logger.error("stage=validate outcome=missing_column columns=%s", missing_columns)
        return df.iloc[0:0], report

    failures: list[ValidationFailure] = []
    invalid_idx: set[int] = set()

    def flag(idx: int, member_id: object, check: str, detail: str) -> None:
        failures.append(ValidationFailure(idx, str(member_id) if pd.notna(member_id) else None, check, detail))
        invalid_idx.add(idx)

    for idx, row in df.iterrows():
        member_id = row.get("member_id")
        for field_name in REQUIRED_FIELDS:
            if str(row.get(field_name, "")).strip() == "":
                flag(idx, member_id, "missing_value", f"required field '{field_name}' is empty")

        enrolment_date = parse_date(row.get("enrolment_date"))
        if row.get("enrolment_date") and enrolment_date is None:
            flag(idx, member_id, "invalid_type", "enrolment_date could not be parsed as a date")
        elif enrolment_date and not (MIN_ENROLMENT_DATE <= enrolment_date <= as_of):
            detail = f"enrolment_date {enrolment_date} outside {MIN_ENROLMENT_DATE}..{as_of}"
            flag(idx, member_id, "invalid_date_range", detail)

        dob = parse_date(row.get("date_of_birth"))
        if row.get("date_of_birth") and dob is None:
            flag(idx, member_id, "invalid_type", "date_of_birth could not be parsed as a date")
        elif dob:
            age = _age_years(dob, as_of)
            if age < 0 or age > MAX_AGE_YEARS:
                detail = f"date_of_birth implies age {age:.1f}, outside 0..{MAX_AGE_YEARS}"
                flag(idx, member_id, "invalid_date_range", detail)

        amount = parse_amount(row.get("premium_amount"))
        if row.get("premium_amount") and amount is None:
            flag(idx, member_id, "invalid_type", "premium_amount could not be parsed as a number")
        elif amount is not None and amount < 0:
            flag(idx, member_id, "negative_value", f"premium_amount {amount} is negative")

        region_code = str(row.get("region_code", "")).strip().upper()
        if region_code and region_code not in VALID_REGIONS:
            flag(idx, member_id, "invalid_region_code", f"region_code '{region_code}' not in {sorted(VALID_REGIONS)}")

        plan_code = str(row.get("plan_code", "")).strip().upper()
        if plan_code and plan_code not in VALID_PLANS:
            flag(idx, member_id, "invalid_plan_code", f"plan_code '{plan_code}' not in {sorted(VALID_PLANS)}")

    duplicated = df["member_id"].astype(str).str.strip()
    dup_mask = duplicated.duplicated(keep=False) & (duplicated != "")
    for idx in df.index[dup_mask]:
        mid = df.at[idx, "member_id"]
        flag(idx, mid, "duplicate_key", f"member_id '{mid}' appears more than once in batch")

    valid_df = df.drop(index=sorted(invalid_idx))
    report = ValidationReport(total_rows=total_rows, valid_rows=len(valid_df), failures=failures)
    logger.info(
        "stage=validate outcome=complete total_rows=%d valid_rows=%d invalid_rows=%d failure_types=%s",
        total_rows, len(valid_df), len(invalid_idx), report.failure_counts,
    )
    return valid_df, report
