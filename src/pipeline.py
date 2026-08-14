"""Orchestrating entrypoint: extract -> validate -> transform -> reconcile -> load.

Deliberately a plain function, not a DAG or scheduler. The original problem
was an inconsistent manual process, not missing infrastructure: what was
needed was one disciplined script that does the same five things in the
same order every time. Orchestration frameworks add scheduling and retry
machinery this repo does not need to demonstrate its point, which is
validation, reconciliation and idempotent writes.
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path

from src.extract import CANONICAL_COLUMNS, extract_all
from src.load import get_connection, load_batch, read_batch
from src.logging_setup import configure_logging, get_logger
from src.reconcile import ReconciliationResult, reconcile_totals
from src.transform import transform_batch
from src.validate import ValidationReport, validate_batch

logger = get_logger(__name__)


@dataclass
class PipelineResult:
    batch_id: str
    extracted_rows: int
    valid_rows: int
    loaded_rows: int
    validation: ValidationReport
    reconciliation: ReconciliationResult | None


def compute_batch_id(df) -> str:
    """Derive a deterministic batch_id from extracted content.

    Identical input always yields the same batch_id, which makes the load
    stage's clean-and-reload-by-batch-id strategy idempotent.
    """
    columns = [c for c in CANONICAL_COLUMNS if c in df.columns]
    content = df[columns].sort_values(by=columns).to_csv(index=False)
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]


def run_pipeline(raw_dir: Path, db_path: Path, reports_dir: Path) -> PipelineResult:
    """Run the full pipeline once and return a summary of every stage."""
    configure_logging(logging.INFO)
    logger.info("stage=pipeline outcome=start raw_dir=%s", raw_dir)

    extracted = extract_all(raw_dir)
    batch_id = compute_batch_id(extracted)
    valid_df, report = validate_batch(extracted)
    report.save(reports_dir / f"validation_{batch_id}.json")

    transformed = transform_batch(valid_df, batch_id)

    conn = get_connection(db_path)
    try:
        loaded_rows = load_batch(conn, transformed, batch_id)
        loaded_df = read_batch(conn, batch_id)
        reconciliation = reconcile_totals(transformed, loaded_df) if not transformed.empty else None
    finally:
        conn.close()

    result = PipelineResult(
        batch_id=batch_id,
        extracted_rows=len(extracted),
        valid_rows=len(valid_df),
        loaded_rows=loaded_rows,
        validation=report,
        reconciliation=reconciliation,
    )
    logger.info(
        "stage=pipeline outcome=complete batch_id=%s extracted_rows=%d valid_rows=%d "
        "loaded_rows=%d reconciliation_matched=%s",
        batch_id, result.extracted_rows, result.valid_rows, result.loaded_rows,
        reconciliation.matched if reconciliation else None,
    )
    return result


if __name__ == "__main__":
    repo_root = Path(__file__).resolve().parent.parent
    outcome = run_pipeline(
        raw_dir=repo_root / "data" / "raw",
        db_path=repo_root / "data" / "warehouse.db",
        reports_dir=repo_root / "reports",
    )
    print(f"batch_id={outcome.batch_id}")
    print(f"extracted_rows={outcome.extracted_rows} valid_rows={outcome.valid_rows} loaded_rows={outcome.loaded_rows}")
    print(f"failure_counts={outcome.validation.failure_counts}")
    if outcome.reconciliation:
        print(f"reconciliation={outcome.reconciliation.to_dict()}")
