import io
from datetime import date, datetime

import boto3
import pyarrow.parquet as pq
import pytest
from conftest import make_feature
from moto import mock_aws

from quakelake import handler, pipeline, transform
from quakelake.quality import QualityError
from quakelake.storage import LocalStore, S3Store


@pytest.fixture(params=["local", "s3"])
def store(request, tmp_path, monkeypatch):
    if request.param == "local":
        yield LocalStore(tmp_path)
        return
    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        monkeypatch.setenv(name, "testing")
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket="test")
        yield S3Store("test", client)


def read(store, month):
    return pq.read_table(io.BytesIO(store.get(pipeline.curated_key(month)))).to_pylist()


NOV_5, NOV_6 = date(2026, 11, 5), date(2026, 11, 6)


def test_loads_typed_rows(store, fake_api):
    fake_api[NOV_5] = [make_feature("a", mag=5, felt=12, tsunami=1)]
    pipeline.run(store, NOV_5, NOV_5)
    (row,) = read(store, "2026-11")
    assert row["event_time"] == datetime(2026, 11, 5, 12)
    assert row["magnitude"] == 5.0
    assert row["region"] == "CA"
    assert row["tsunami_flag"] is True
    assert (row["longitude"], row["latitude"], row["depth_km"]) == (-117.5, 35.7, 8.2)


def test_running_twice_changes_nothing(store, fake_api):
    fake_api[NOV_5] = [make_feature("a"), make_feature("b")]
    pipeline.run(store, NOV_5, NOV_5)
    first = {key: store.get(key) for key in store.list("")}
    pipeline.run(store, NOV_5, NOV_5)
    assert {key: store.get(key) for key in store.list("")} == first


def test_revised_and_deleted_events_are_picked_up(store, fake_api):
    fake_api[NOV_5] = [make_feature("a", mag=4.0), make_feature("deleted-later")]
    pipeline.run(store, NOV_5, NOV_5)
    fake_api[NOV_5] = [make_feature("a", mag=4.6, updated="2026-11-07T00:00:00")]
    pipeline.run(store, NOV_5, NOV_5)
    rows = read(store, "2026-11")
    assert [(r["event_id"], r["magnitude"]) for r in rows] == [("a", 4.6)]


def test_other_days_in_the_month_survive_a_reload(store, fake_api):
    fake_api[NOV_5] = [make_feature("a")]
    fake_api[NOV_6] = [make_feature("b", when="2026-11-06T01:00:00")]
    pipeline.run(store, NOV_5, NOV_6)
    pipeline.run(store, NOV_6, NOV_6)
    assert [r["event_id"] for r in read(store, "2026-11")] == ["a", "b"]


def test_event_that_moved_across_midnight_is_kept_once(store, fake_api):
    fake_api[NOV_5] = [make_feature("a", when="2026-11-05T23:59:59")]
    fake_api[NOV_6] = [make_feature("a", when="2026-11-06T00:00:01", updated="2026-11-08T00:00:00")]
    pipeline.run(store, NOV_5, NOV_6)
    (row,) = read(store, "2026-11")
    assert row["event_date"] == NOV_6


def test_range_across_months_builds_both(store, fake_api):
    fake_api[date(2026, 10, 31)] = [make_feature("a", when="2026-10-31T10:00:00")]
    fake_api[date(2026, 11, 1)] = [make_feature("b", when="2026-11-01T10:00:00")]
    reports = pipeline.run(store, date(2026, 10, 31), date(2026, 11, 1))
    assert [r["month"] for r in reports] == ["2026-10", "2026-11"]


def test_bad_data_does_not_replace_good_data(store, fake_api):
    fake_api[NOV_5] = [make_feature("a")]
    pipeline.run(store, NOV_5, NOV_5)
    before = store.get(pipeline.curated_key("2026-11"))
    fake_api[NOV_5] = [make_feature("a", coordinates=[10, 95, 5])]
    with pytest.raises(QualityError, match="latitude out of range"):
        pipeline.run(store, NOV_5, NOV_5)
    assert store.get(pipeline.curated_key("2026-11")) == before


def test_null_magnitude_is_reported_not_rejected(store, fake_api):
    fake_api[NOV_5] = [make_feature("a", mag=None), make_feature("b", mag=-0.4)]
    (report,) = pipeline.run(store, NOV_5, NOV_5)
    assert (report["rows"], report["null_magnitudes"]) == (2, 1)


def test_unusual_line_characters_survive_the_raw_layer():
    feature = make_feature(place="A\u2028B\x85C, Chile")
    assert transform.from_ndjson_gz(transform.to_ndjson_gz([feature])) == [feature]


def test_lambda_window():
    today = date(2026, 12, 3)
    assert handler.window({}, today, 7) == (date(2026, 11, 26), date(2026, 12, 2))
    given = {"start": "2026-11-01", "end": "2026-11-02"}
    assert handler.window(given, today, 7) == (date(2026, 11, 1), date(2026, 11, 2))
