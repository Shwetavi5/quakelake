"""Checks that run before a month of data is published."""

from collections import Counter


class QualityError(RuntimeError):
    """The data broke a rule, so nothing was published."""


def check_month(rows: list[dict], month: str) -> dict:
    """Raise QualityError on bad data. Return counts worth logging."""
    problems = []
    if not rows:
        problems.append("no rows")

    duplicates = [k for k, n in Counter(r["event_id"] for r in rows).items() if n > 1]
    if duplicates:
        problems.append(f"{len(duplicates)} duplicate event ids, such as {duplicates[0]}")

    rules = {
        "wrong month": lambda r: r["event_time"].strftime("%Y-%m") != month,
        "missing coordinates": lambda r: r["latitude"] is None or r["longitude"] is None,
        "latitude out of range": lambda r: (
            r["latitude"] is not None and not -90 <= r["latitude"] <= 90
        ),
        "longitude out of range": lambda r: (
            r["longitude"] is not None and not -180 <= r["longitude"] <= 180
        ),
        # Very small quakes really do have negative magnitudes.
        "magnitude out of range": lambda r: (
            r["magnitude"] is not None and not -5 <= r["magnitude"] <= 10
        ),
    }
    for name, is_bad in rules.items():
        bad = [r["event_id"] for r in rows if is_bad(r)]
        if bad:
            problems.append(f"{len(bad)} rows with {name}, such as {bad[0]}")

    if problems:
        raise QualityError(f"{month}: " + "; ".join(problems))

    # A missing magnitude is normal for some events: report it, don't fail.
    return {
        "month": month,
        "rows": len(rows),
        "null_magnitudes": sum(r["magnitude"] is None for r in rows),
    }
