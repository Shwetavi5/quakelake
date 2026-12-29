"""Turn raw GeoJSON features into a typed, deduplicated Parquet table."""

import gzip
import io
import json
from datetime import UTC, datetime

import pyarrow as pa
import pyarrow.parquet as pq

# Keep in step with the CuratedTable columns in infra/template.yaml.
# tests/test_template.py fails if the two differ.
SCHEMA = pa.schema(
    [
        ("event_id", pa.string()),
        ("event_time", pa.timestamp("ms")),
        ("updated_time", pa.timestamp("ms")),
        ("event_date", pa.date32()),
        ("magnitude", pa.float64()),
        ("magnitude_type", pa.string()),
        ("place", pa.string()),
        ("region", pa.string()),
        ("event_type", pa.string()),
        ("review_status", pa.string()),
        ("tsunami_flag", pa.bool_()),
        ("significance", pa.int32()),
        ("felt_reports", pa.int32()),
        ("alert_level", pa.string()),
        ("latitude", pa.float64()),
        ("longitude", pa.float64()),
        ("depth_km", pa.float64()),
    ]
)


def to_ndjson_gz(features: list[dict]) -> bytes:
    """One feature per line, which is the layout Athena's JSON reader needs."""
    lines = "\n".join(json.dumps(f, separators=(",", ":")) for f in features)
    # A fixed mtime makes the same input produce the same bytes.
    return gzip.compress(lines.encode() + b"\n", mtime=0)


def from_ndjson_gz(body: bytes) -> list[dict]:
    # Split on \n only: splitlines() also breaks on characters that JSON allows.
    return [json.loads(line) for line in gzip.decompress(body).split(b"\n") if line]


def from_millis(value: int | None) -> datetime | None:
    if value is None:
        return None
    return datetime.fromtimestamp(value / 1000, tz=UTC).replace(tzinfo=None)


def region_of(place: str | None) -> str | None:
    """'10 km NE of Ridgecrest, CA' becomes 'CA'."""
    if not place:
        return None
    return place.rsplit(",", 1)[-1].strip() or None


def flatten(feature: dict) -> dict:
    props = feature["properties"]
    longitude, latitude, depth = feature["geometry"]["coordinates"]
    event_time = from_millis(props["time"])
    return {
        "event_id": feature["id"],
        "event_time": event_time,
        "updated_time": from_millis(props.get("updated")),
        "event_date": event_time.date(),
        "magnitude": props.get("mag"),
        "magnitude_type": props.get("magType"),
        "place": props.get("place"),
        "region": region_of(props.get("place")),
        "event_type": props.get("type"),
        "review_status": props.get("status"),
        "tsunami_flag": bool(props.get("tsunami")),
        "significance": props.get("sig"),
        "felt_reports": props.get("felt"),
        "alert_level": props.get("alert"),
        "latitude": latitude,
        "longitude": longitude,
        "depth_km": depth,
    }


def deduplicate(rows: list[dict]) -> list[dict]:
    """Keep the most recently updated version of each event."""
    latest: dict[str, dict] = {}
    for row in rows:
        seen = latest.get(row["event_id"])
        updated = row["updated_time"] or datetime.min
        if seen is None or updated >= (seen["updated_time"] or datetime.min):
            latest[row["event_id"]] = row
    return sorted(latest.values(), key=lambda r: (r["event_time"], r["event_id"]))


def to_parquet(rows: list[dict]) -> bytes:
    table = pa.Table.from_pylist(rows, schema=SCHEMA)
    buffer = io.BytesIO()
    pq.write_table(table, buffer, compression="snappy")
    return buffer.getvalue()
