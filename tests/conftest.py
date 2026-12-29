from datetime import UTC, date, datetime

import pytest


def make_feature(event_id="us1", when="2026-11-05T12:00:00", updated=None, **props):
    """A feature in the shape the USGS API returns."""

    def millis(text):
        return int(datetime.fromisoformat(text).replace(tzinfo=UTC).timestamp() * 1000)

    coordinates = props.pop("coordinates", [-117.5, 35.7, 8.2])
    return {
        "type": "Feature",
        "id": event_id,
        "properties": {
            "mag": 2.4,
            "place": "10 km NE of Ridgecrest, CA",
            "time": millis(when),
            "updated": millis(updated or when),
            "tz": None,
            "url": f"https://earthquake.usgs.gov/earthquakes/eventpage/{event_id}",
            "felt": None,
            "alert": None,
            "status": "reviewed",
            "tsunami": 0,
            "sig": 89,
            "magType": "ml",
            "type": "earthquake",
            "title": "M 2.4 - 10 km NE of Ridgecrest, CA",
            **props,
        },
        "geometry": {"type": "Point", "coordinates": coordinates},
    }


@pytest.fixture
def fake_api(monkeypatch):
    """Replace the API with a dict of day -> features that a test can edit."""
    days: dict[date, list[dict]] = {}
    monkeypatch.setattr("quakelake.extract.fetch_day", lambda day: days[day])
    return days
