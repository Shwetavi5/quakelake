"""Land raw days, then rebuild each month they touch."""

import json
import logging
from datetime import date

from . import extract, quality, transform

log = logging.getLogger("quakelake")


def raw_key(day: date) -> str:
    return f"raw/events/event_date={day.isoformat()}/events.json.gz"


def curated_key(month: str) -> str:
    return f"curated/events/event_month={month}/events.parquet"


def land_day(store, day: date) -> int:
    features = extract.fetch_day(day)
    store.put(raw_key(day), transform.to_ndjson_gz(features))
    return len(features)


def build_month(store, month: str) -> dict:
    """Rebuild one month from its raw files, replacing the previous version."""
    keys = store.list(f"raw/events/event_date={month}-")
    rows = [
        transform.flatten(feature)
        for key in keys
        for feature in transform.from_ndjson_gz(store.get(key))
    ]
    rows = transform.deduplicate(rows)
    report = quality.check_month(rows, month)  # raises before anything is written
    body = transform.to_parquet(rows)
    store.put(curated_key(month), body)
    return {**report, "raw_files": len(keys), "parquet_bytes": len(body)}


def run(store, start: date, end: date) -> list[dict]:
    """Safe to repeat: every write replaces a file with a fixed name."""
    days = extract.date_range(start, end)
    for day in days:
        count = land_day(store, day)
        log.info(json.dumps({"step": "raw", "day": day.isoformat(), "events": count}))
    reports = []
    for month in sorted({day.strftime("%Y-%m") for day in days}):
        report = build_month(store, month)
        log.info(json.dumps({"step": "curated", **report}))
        reports.append(report)
    return reports
