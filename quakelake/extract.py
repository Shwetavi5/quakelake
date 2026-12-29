"""Fetch one UTC day of earthquakes from the USGS API."""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

API_URL = "https://earthquake.usgs.gov/fdsnws/event/1/query"
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class ExtractError(RuntimeError):
    """The API response is missing, incomplete or empty."""


def build_url(day: date) -> str:
    # The end is the last millisecond of the day, so that an event at exactly
    # midnight belongs to one day only.
    params = {
        "format": "geojson",
        "starttime": f"{day.isoformat()}T00:00:00.000",
        "endtime": f"{day.isoformat()}T23:59:59.999",
        "orderby": "time-asc",
    }
    return f"{API_URL}?{urllib.parse.urlencode(params)}"


def get_json(url: str, attempts: int = 4, timeout: int = 30) -> dict:
    """GET with exponential backoff on temporary errors only."""
    for attempt in range(1, attempts + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "quakelake/1.0"})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            # A 400 will fail the same way every time, so don't retry it.
            if error.code not in RETRYABLE_STATUS or attempt == attempts:
                raise ExtractError(f"USGS returned HTTP {error.code} for {url}") from error
        except (OSError, json.JSONDecodeError) as error:
            if attempt == attempts:
                raise ExtractError(f"Could not read {url}: {error}") from error
        time.sleep(2**attempt)
    raise ExtractError("attempts must be at least 1")


def fetch_day(day: date) -> list[dict]:
    """Return the GeoJSON features for a day, or raise if they look incomplete."""
    payload = get_json(build_url(day))
    features = payload.get("features", [])
    expected = payload.get("metadata", {}).get("count")
    if expected is not None and expected != len(features):
        raise ExtractError(f"{day}: API reported {expected} events but sent {len(features)}")
    if not features:
        # The world has many earthquakes every day. Zero means a source problem,
        # and writing it would replace good data with nothing.
        raise ExtractError(f"{day}: API returned no events")
    return features


def date_range(start: date, end: date) -> list[date]:
    """All days from start to end, both included."""
    if end < start:
        raise ValueError(f"end {end} is before start {start}")
    return [start + timedelta(days=n) for n in range((end - start).days + 1)]
