# Runbook: Operations Data Pipeline

Written for whoever is on call when this pipeline is flagged at 3am, not for someone reading the code for the first time. If you already know the codebase, skip to the section you need.

## What this pipeline does

Reads daily partner enrolment files from five regional office CSVs, validates every row, standardises the survivors, reconciles the load against what was validated, and writes them to a SQLite warehouse. It runs as one plain Python process — there is no scheduler to check, no DAG UI, no cluster. If it needs to run, someone (or a cron entry) runs `python -m src.pipeline`.

## How to run it

```bash
# from the repo root, with .venv activated
python scripts/generate_synthetic_data.py   # only needed once, or to regenerate sample data
python -m src.pipeline
```

Output goes to stdout as structured log lines (`timestamp level module message`) and the process prints a final summary: `batch_id`, `extracted_rows`, `valid_rows`, `loaded_rows`, `failure_counts`, and the reconciliation result. Exit code is 0 whether or not invalid rows were found — invalid rows are an expected, handled outcome, not a pipeline failure. Treat a non-zero exit code (an uncaught exception) as a real incident: something the validation layer did not anticipate.

## Reading the validation failure report

Every run writes `reports/validation_<batch_id>.json`. Structure:

```json
{
  "total_rows": 754,
  "valid_rows": 724,
  "invalid_rows": 30,
  "failure_counts": {"invalid_region_code": 3, "duplicate_key": 8, "...": "..."},
  "failures": [
    {"row_index": 0, "member_id": "MDXB0001", "check": "invalid_region_code", "detail": "region_code 'ZZZ' not in [...]"}
  ]
}
```

`failure_counts` gives you the shape of the problem at a glance. `failures` gives you the exact row and reason for each one — cross-reference `member_id` against the source office's file to find the original bad row.

### What each check means and its likely real-world cause

| check | likely cause |
|---|---|
| `missing_column` | An office changed their export format (renamed/dropped a column) without telling anyone. Whole file is rejected — nothing loads until the file is fixed or `extract.py`'s column map is updated for that office. |
| `missing_value` | A required field was blank in the source system, or an export/ETL step on the office's side truncated a row. |
| `invalid_type` | A date or amount could not be parsed — usually a new date format or currency notation an office started using that `extract.py` does not yet know about. |
| `invalid_date_range` | Enrolment date in the future, before 2015, or a date of birth implying an age outside 0–120. Usually a typo (wrong century, swapped day/month) or a genuine data entry error at the source. |
| `negative_value` | Premium amount is negative — almost always a sign error in an office's billing extract, not a real negative charge. |
| `invalid_region_code` / `invalid_plan_code` | The row references a region or plan code outside the known reference set. Either a typo, or the reference set in `validate.py` is stale (a new plan or office was added and nobody updated the code). |
| `duplicate_key` | The same `member_id` appears more than once in the batch — a resend, a copy-paste error, or an office double-submitting a file. All occurrences are flagged; investigate before deciding which (if any) is authoritative. |

Rows with any failure are excluded from `transform`/`load`. They are not deleted anywhere — the failure report is the record of what did not make it in, and the original raw file is untouched, so nothing is lost.

## Safe re-running

The pipeline is idempotent by design: `batch_id` is a content hash of the extracted input, and the load stage deletes-then-reinserts rows for that exact `batch_id`. Re-running on unchanged input is always safe — it will not duplicate or corrupt data, and produces byte-identical output. This is proven in `tests/test_pipeline.py::test_pipeline_rerun_on_same_input_is_idempotent` and `tests/test_load.py::test_load_batch_is_idempotent_on_rerun`.

If the source files changed since the last run (new day's data), re-running produces a new `batch_id` and adds a new batch alongside the previous one — it does not overwrite unrelated batches. If you need to force a full reprocess of one day's file, just re-run; there is no state to clear first.

## Escalation and rollback

- **Reconciliation mismatch** (`reconciliation.matched == false`): the row count or premium total between what was validated and what landed in the warehouse disagree beyond tolerance. This should not happen under normal operation — it indicates a bug in `load.py` or a partial write (e.g. process killed mid-load). Do not re-run blindly; first check the SQLite file is not corrupted (`sqlite3 data/warehouse.db "PRAGMA integrity_check;"`), then re-run and confirm reconciliation passes.
- **A large, unexpected jump in `failure_counts`**: likely an upstream office changed their export format or had a bad day. Do not silently ignore — a spike in `missing_value` or `invalid_type` for one region usually means that region's whole file is subtly broken, not that individual members have bad data.
- **Rollback**: to remove a specific batch from the warehouse, delete its rows directly: `DELETE FROM enrolments WHERE batch_id = '<batch_id>';`. Because loads are batch-scoped, this cannot affect any other day's data.
- **When in doubt**: the validation report and structured logs are the full audit trail for a run. Nothing is inferred or silently corrected — every accepted row passed every check, and every rejected row has a stated reason.
