import io
import json
import urllib.error
from datetime import date

import pytest
from conftest import make_feature

from quakelake import extract

DAY = date(2026, 11, 5)


def reply(monkeypatch, *answers):
    """Make urlopen give these answers in turn. Returns the list of calls."""
    calls, queue = [], list(answers)

    def fake_urlopen(request, timeout):
        calls.append(request.full_url)
        answer = queue.pop(0)
        if isinstance(answer, int):
            raise urllib.error.HTTPError(request.full_url, answer, "error", {}, None)
        return io.BytesIO(json.dumps(answer).encode())

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    return calls


def test_url_covers_exactly_one_day():
    url = extract.build_url(DAY)
    assert "starttime=2026-11-05T00%3A00%3A00.000" in url
    assert "endtime=2026-11-05T23%3A59%3A59.999" in url


def test_retries_temporary_errors(monkeypatch):
    good = {"metadata": {"count": 1}, "features": [make_feature()]}
    calls = reply(monkeypatch, 503, 429, good)
    assert len(extract.fetch_day(DAY)) == 1
    assert len(calls) == 3


def test_does_not_retry_a_bad_request(monkeypatch):
    calls = reply(monkeypatch, 400)
    with pytest.raises(extract.ExtractError, match="400"):
        extract.fetch_day(DAY)
    assert len(calls) == 1


@pytest.mark.parametrize(
    "payload, message",
    [
        ({"metadata": {"count": 0}, "features": []}, "no events"),
        ({"metadata": {"count": 9}, "features": [make_feature()]}, "reported 9"),
    ],
)
def test_rejects_empty_or_partial_days(monkeypatch, payload, message):
    reply(monkeypatch, payload)
    with pytest.raises(extract.ExtractError, match=message):
        extract.fetch_day(DAY)


def test_date_range_includes_both_ends():
    assert len(extract.date_range(date(2026, 10, 30), date(2026, 11, 2))) == 4
    with pytest.raises(ValueError):
        extract.date_range(DAY, date(2026, 11, 4))
