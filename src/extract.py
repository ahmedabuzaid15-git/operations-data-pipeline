"""Extract stage: read regional partner files into one canonical schema.

The five offices never agreed on a file format (columns, date formats,
currency notation). This is the one place that per-office knowledge lives,
so every later stage can assume canonical column names.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from src.logging_setup import get_logger

logger = get_logger(__name__)

CANONICAL_COLUMNS = [
    "member_id",
    "region_code",
    "plan_code",
    "enrolment_date",
    "date_of_birth",
    "premium_amount",
    "status",
]

# DXB, MIA, SGP already use canonical column names; LON and HKG do not.
REGION_COLUMN_MAPS: dict[str, dict[str, str]] = {
    "LON": {
        "Member_ID": "member_id",
        "Region": "region_code",
        "Plan": "plan_code",
        "Enrolment_Date": "enrolment_date",
        "DOB": "date_of_birth",
        "Premium": "premium_amount",
        "Status": "status",
    },
    "HKG": {
        "memberId": "member_id",
        "regionCode": "region_code",
        "planCode": "plan_code",
        "enrolDate": "enrolment_date",
        "dob": "date_of_birth",
        "premiumAmount": "premium_amount",
        "status": "status",
    },
}

REGION_FILES = {
    "DXB": "dxb_enrolments.csv",
    "LON": "lon_enrolments.csv",
    "HKG": "hkg_enrolments.csv",
    "MIA": "mia_enrolments.csv",
    "SGP": "sgp_enrolments.csv",
}

_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%b-%Y")
_AMOUNT_PATTERN = re.compile(r"[^0-9.\-]")


def _clean_text(value: object) -> str | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip()
    return text or None


def parse_date(value: object) -> date | None:
    """Parse a date written in any of the formats used across offices."""
    text = _clean_text(value)
    if text is None:
        return None
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def parse_amount(value: object) -> float | None:
    """Parse a premium amount, stripping currency symbols and separators."""
    text = _clean_text(value)
    if text is None:
        return None
    cleaned = _AMOUNT_PATTERN.sub("", text)
    if not cleaned or cleaned in ("-", "."):
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def read_region_file(path: Path, region_code: str) -> pd.DataFrame:
    """Read one office's raw CSV and rename its columns to the canonical schema."""
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    rename_map = REGION_COLUMN_MAPS.get(region_code, {})
    df = df.rename(columns=rename_map)
    for col in df.columns:
        df[col] = df[col].astype(str).str.strip()
    df["source_file"] = path.name
    return df


def extract_all(raw_dir: Path) -> pd.DataFrame:
    """Read every configured regional file and concatenate into one batch."""
    frames = []
    for region_code, filename in REGION_FILES.items():
        path = raw_dir / filename
        if not path.exists():
            logger.warning("stage=extract region=%s outcome=missing_file path=%s", region_code, path)
            continue
        df = read_region_file(path, region_code)
        logger.info("stage=extract region=%s outcome=read rows=%d", region_code, len(df))
        frames.append(df)
    combined = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=CANONICAL_COLUMNS)
    logger.info("stage=extract region=ALL outcome=complete rows=%d", len(combined))
    return combined
