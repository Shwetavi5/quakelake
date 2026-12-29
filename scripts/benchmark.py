"""Ask Athena the same question of raw JSON and of Parquet, and compare.

python scripts/benchmark.py --start 2026-01 --end 2026-11

Load those months completely first. Writes docs/benchmark.md.
"""

import argparse
import calendar
import re
import statistics
import time
from pathlib import Path

import boto3

ROOT = Path(__file__).resolve().parent.parent
STACK = "quakelake"

RAW_SQL = """
SELECT properties.type AS event_type,
       COUNT(DISTINCT id) AS events,
       ROUND(MAX(properties.mag), 1) AS strongest
FROM raw_events
WHERE event_date BETWEEN '{start}-01' AND '{end_day}'
GROUP BY 1 ORDER BY 1
"""

CURATED_SQL = """
SELECT event_type,
       COUNT(DISTINCT event_id) AS events,
       ROUND(MAX(magnitude), 1) AS strongest
FROM events
WHERE event_month BETWEEN '{start}' AND '{end}'
GROUP BY 1 ORDER BY 1
"""


def month(value: str) -> str:
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", value):
        raise argparse.ArgumentTypeError("use YYYY-MM")
    return value


def run_query(athena, sql: str) -> dict:
    query_id = athena.start_query_execution(
        QueryString=sql,
        WorkGroup=STACK,
        QueryExecutionContext={"Database": "quakelake"},
        # Without this, a repeat could be answered from cache and scan nothing.
        ResultReuseConfiguration={"ResultReuseByAgeConfiguration": {"Enabled": False}},
    )["QueryExecutionId"]
    while True:
        execution = athena.get_query_execution(QueryExecutionId=query_id)["QueryExecution"]
        state = execution["Status"]["State"]
        if state == "SUCCEEDED":
            break
        if state in ("FAILED", "CANCELLED"):
            raise SystemExit(f"Query {state}: {execution['Status'].get('StateChangeReason')}")
        time.sleep(1)
    rows = athena.get_query_results(QueryExecutionId=query_id)["ResultSet"]["Rows"]
    return {
        "bytes": execution["Statistics"]["DataScannedInBytes"],
        "ms": execution["Statistics"]["EngineExecutionTimeInMillis"],
        "rows": [[cell.get("VarCharValue") for cell in row["Data"]] for row in rows[1:]],
    }


def report(raw: list[dict], curated: list[dict], start: str, end: str) -> str:
    raw_bytes, curated_bytes = raw[0]["bytes"], curated[0]["bytes"]
    raw_ms = statistics.median(r["ms"] for r in raw)
    curated_ms = statistics.median(r["ms"] for r in curated)
    saving = 100 * (1 - curated_bytes / raw_bytes)
    return f"""# Benchmark: raw JSON and Parquet

The same question was asked of both tables for {start} to {end}: event count and
strongest magnitude by event type. Times are the median of {len(raw)} runs.

| Table | Data scanned | Engine time |
|---|---:|---:|
| raw_events (gzipped JSON) | {raw_bytes / 1e6:.2f} MB | {raw_ms:,.0f} ms |
| events (Parquet) | {curated_bytes / 1e6:.2f} MB | {curated_ms:,.0f} ms |

Parquet scanned **{saving:.1f}% less data**. Both tables gave the same answer.

Athena has a minimum charge per query, so at this size the bill for one query may
not change. The percentage is what matters as the data grows.
"""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", type=month, required=True, help="YYYY-MM")
    parser.add_argument("--end", type=month, required=True, help="YYYY-MM")
    parser.add_argument("--region", help="default: the region in your AWS profile")
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()
    athena = boto3.client("athena", region_name=args.region)
    year, number = map(int, args.end.split("-"))
    end_day = f"{args.end}-{calendar.monthrange(year, number)[1]}"
    names = {"start": args.start, "end": args.end, "end_day": end_day}
    raw = [run_query(athena, RAW_SQL.format(**names)) for _ in range(args.runs)]
    curated = [run_query(athena, CURATED_SQL.format(**names)) for _ in range(args.runs)]
    if not raw[0]["rows"]:
        raise SystemExit("No data in that range. Load it first.")
    if raw[0]["rows"] != curated[0]["rows"]:
        raise SystemExit(
            f"The tables disagree, so the benchmark is not valid.\n"
            f"raw:     {raw[0]['rows']}\ncurated: {curated[0]['rows']}"
        )
    text = report(raw, curated, args.start, args.end)
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "benchmark.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
