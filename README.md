# quakelake

A small, scheduled data pipeline on AWS. Every day it loads worldwide earthquake
data from the [USGS API](https://earthquake.usgs.gov/fdsnws/event/1/) into S3, converts
it to partitioned Parquet, and makes it queryable with SQL in Athena.

```mermaid
flowchart LR
    USGS[USGS API] --> L[Lambda<br/>daily, 06:20 UTC]
    EB[EventBridge] --> L
    L -->|1. gzipped JSON, by day| RAW[(S3 raw)]
    RAW -->|2. dedupe + quality checks| L
    L -->|3. Parquet, by month| CUR[(S3 curated)]
    RAW --> GLUE[Glue Data Catalog]
    CUR --> GLUE
    GLUE --> ATH[Athena SQL]
    L -. on failure .-> CW[CloudWatch alarm] --> SNS[Email]
```

**Stack:** Python, S3, Lambda, Glue Data Catalog, Athena, EventBridge, CloudWatch,
SNS, IAM, CloudFormation, GitHub Actions

## Results

Measured on AWS with 129,968 seismic events from January to November 2026:

| Table | Data scanned | Engine time |
|---|---:|---:|
| Raw gzipped JSON | 11.31 MB | 1,193 ms |
| Partitioned Parquet | 1.20 MB | 511 ms |

For the same question and the same answer, Parquet scanned **89.4% less data**.
[How it was measured](docs/benchmark.md).

## Design choices

| Choice | Reason |
|---|---|
| Keep raw JSON and Parquet separately | Raw files allow a rebuild if the logic changes, without calling the API again. |
| Reload the last 7 days on every run | USGS revises events after publishing them. `sql/03_review_lag.sql` measures how often a change comes later than that. |
| Replace whole files under fixed names | A run can be repeated or retried without creating duplicates. |
| Raw by day, Parquet by month | Days match how data arrives. Months avoid hundreds of tiny Parquet files. |
| Check quality before publishing | Bad data stops the run, and the last good Parquet file stays in place. |
| Partition projection, no Glue crawler | Athena derives partitions from a naming rule, so there is no crawler to run or pay for. |
| Lambda, not Spark | One month of this data fits easily in memory. |

## Run it locally (no AWS account needed)

Needs Python 3.13.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m pytest -q
python -m quakelake.cli --start 2026-11-01 --end 2026-11-30 --target ./data
```

## Deploy to AWS

Needs the AWS CLI, signed in with `aws login`. That gives temporary credentials, so there are
no access keys to store.

```bash
python scripts/deploy.py --email you@example.com
python -m quakelake.cli --start 2026-01-01 --end 2026-11-30 --target s3://BUCKET
```

The deploy prints the bucket name to use in the second command. Then:

1. Open Athena, choose the `quakelake` workgroup and database, and run a query from `sql/`.
2. Compare raw JSON with Parquet: `python scripts/benchmark.py --start 2026-01 --end 2026-11`.
   This writes the measured results to `docs/benchmark.md`.
3. Delete everything when finished: `python scripts/destroy.py`.

**Cost controls:** a $5 monthly budget with an email warning at 50%, a 1 GB scan limit per
query, query results deleted after 7 days, and logs deleted after 14.

## Limits, and what would change at 100x the data

- **Whole months are rebuilt in memory.** At 100x I would move the transform to Glue
  Spark or Athena `INSERT INTO`, and use Apache Iceberg to merge changed rows.
- **Raw days are fetched one at a time.** A large backfill would use a queue with several
  workers, within the API's limits.
- **An event whose time moves across a month boundary** can appear in both months until
  both are reloaded. Deduplication works within one month.
- **Changes made more than 7 days later** are missed unless that range is loaded again.

## Tests

The tests cover retries, incomplete API responses, repeated runs, revised and deleted
events, and failed quality checks. They use a mock S3, and check that the Glue table matches
the Parquet schema. The analysis queries run in DuckDB. GitHub Actions runs everything on
each push.

Built with [Claude Code](https://claude.com/product/claude-code).
