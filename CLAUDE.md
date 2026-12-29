# quakelake

USGS earthquakes -> S3 (raw JSON, curated Parquet) -> Glue Data Catalog -> Athena.
This is a portfolio project. The owner must be able to explain every part in an interview,
so prefer simple code and explain the reason for each change.

## Commands

- Tests: `python -m pytest -q`
- Lint: `ruff check . && ruff format --check . && cfn-lint infra/template.yaml`
- Local run: `python -m quakelake.cli --start 2026-11-01 --end 2026-11-02 --target ./data`
- Deploy: `python scripts/deploy.py --email ADDRESS`
- Benchmark: `python scripts/benchmark.py --start YYYY-MM --end YYYY-MM`

## Layout

- `quakelake/extract.py` API calls; `transform.py` flatten, dedupe, Parquet; `quality.py`
  checks; `pipeline.py` ties them together; `handler.py` Lambda; `cli.py` terminal
- `infra/template.yaml` all AWS resources
- `scripts/` deploy, benchmark, destroy
- `sql/` Athena queries

## Rules

- Every write must stay repeatable: fixed file names, replaced whole.
- Quality checks run before the Parquet file is written.
- A change to `SCHEMA` in `transform.py` needs the same change in the `CuratedTable` columns.
- `requirements.txt` goes into Lambda, which has a 250 MB limit. Other tools belong in
  `requirements-dev.txt`.
- The IAM role gets only the exact actions and paths it needs.
- Never put made-up numbers in the README or docs. Use measured results only.
- Ask before running deploy, destroy, or any command that changes AWS.
- Never write credentials into a file or a message.
