"""Lambda entry point."""

import logging
import os
from datetime import UTC, date, datetime, timedelta

from . import pipeline
from .storage import S3Store

logging.getLogger().setLevel(logging.INFO)


def window(event: dict, today: date, lookback_days: int) -> tuple[date, date]:
    """Dates from the event if given, otherwise the last N complete UTC days."""
    if event.get("start") and event.get("end"):
        return date.fromisoformat(event["start"]), date.fromisoformat(event["end"])
    return today - timedelta(days=lookback_days), today - timedelta(days=1)


def handler(event, context):
    # USGS revises events for days afterwards, so each run reloads a few days.
    lookback = int(os.environ.get("LOOKBACK_DAYS", "7"))
    start, end = window(event or {}, datetime.now(UTC).date(), lookback)
    reports = pipeline.run(S3Store(os.environ["DATA_BUCKET"]), start, end)
    return {"start": start.isoformat(), "end": end.isoformat(), "months": reports}
