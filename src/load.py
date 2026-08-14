"""Load stage: write transformed rows into the warehouse, idempotently.

Strategy: clean-and-reload-by-batch-id. batch_id is a content hash of the
extracted input (see pipeline.compute_batch_id), so re-running on unchanged
input reuses the same batch_id. Loading deletes any existing rows for that
batch_id first, then inserts the fresh set, so a repeat run leaves the
warehouse in the identical end state instead of duplicating rows.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

from src.logging_setup import get_logger

logger = get_logger(__name__)

TABLE_NAME = "enrolments"

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
    member_id TEXT NOT NULL,
    region_code TEXT NOT NULL,
    plan_code TEXT NOT NULL,
    enrolment_date TEXT NOT NULL,
    date_of_birth TEXT NOT NULL,
    premium_amount REAL NOT NULL,
    status TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    PRIMARY KEY (member_id)
);
"""


def get_connection(db_path: Path) -> sqlite3.Connection:
    """Open (creating if needed) the warehouse SQLite database."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute(SCHEMA)
    conn.commit()
    return conn


def load_batch(conn: sqlite3.Connection, df: pd.DataFrame, batch_id: str) -> int:
    """Idempotently load a transformed batch: delete-then-insert by batch_id."""
    conn.execute(f"DELETE FROM {TABLE_NAME} WHERE batch_id = ?", (batch_id,))
    if not df.empty:
        df.to_sql(TABLE_NAME, conn, if_exists="append", index=False)
    conn.commit()
    loaded = read_batch(conn, batch_id)
    logger.info("stage=load outcome=complete batch_id=%s rows=%d", batch_id, len(loaded))
    return len(loaded)


def read_batch(conn: sqlite3.Connection, batch_id: str) -> pd.DataFrame:
    """Read back the rows currently stored for a batch."""
    return pd.read_sql(f"SELECT * FROM {TABLE_NAME} WHERE batch_id = ?", conn, params=(batch_id,))


def read_all(conn: sqlite3.Connection) -> pd.DataFrame:
    """Read every row currently in the warehouse table."""
    return pd.read_sql(f"SELECT * FROM {TABLE_NAME}", conn)
