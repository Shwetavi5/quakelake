"""Run the queries in DuckDB over real pipeline output.

DuckDB is not Athena, so this proves the logic and column names, not that Athena
accepts every function. The first run in Athena is still the final check.
"""

from datetime import date
from pathlib import Path

import duckdb
import pytest
from conftest import make_feature

from quakelake import pipeline
from quakelake.storage import LocalStore

SQL = Path(__file__).resolve().parent.parent / "sql"


@pytest.fixture
def db(tmp_path, fake_api):
    fake_api[date(2026, 10, 9)] = [
        make_feature("oct", when="2026-10-09T10:00:00", mag=5.5, place="near Tokyo, Japan")
    ]
    fake_api[date(2026, 11, 5)] = [
        make_feature("nov1", mag=6.1, updated="2026-11-20T00:00:00"),
        make_feature("nov2", mag=2.0),
        make_feature("blast", mag=9.0, type="quarry blast"),
    ]
    store = LocalStore(tmp_path)
    for day in list(fake_api):
        pipeline.run(store, day, day)
    connection = duckdb.connect()
    files = f"{tmp_path.as_posix()}/curated/events/*/*.parquet"
    connection.execute(
        f"CREATE VIEW events AS SELECT * FROM read_parquet('{files}', "
        "hive_partitioning = true, hive_types_autocast = false)"
    )
    return connection


def query(db, name):
    return db.execute((SQL / name).read_text()).fetchall()


def test_monthly_activity(db):
    assert query(db, "01_monthly_activity.sql") == [
        ("2026-10", 1, None, 1, 5.5),
        ("2026-11", 2, 1, 1, 6.1),
    ]


def test_strongest_by_region(db):
    rows = query(db, "02_strongest_by_region.sql")
    assert [(r[0], r[3]) for r in rows] == [("CA", 6.1), ("Japan", 5.5)]


def test_review_lag(db):
    ((status, events, _, late),) = query(db, "03_review_lag.sql")
    assert (status, events, late) == ("reviewed", 4, 1)
