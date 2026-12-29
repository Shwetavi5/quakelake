"""Run the pipeline from a terminal.

python -m quakelake.cli --start 2026-11-01 --end 2026-11-30 --target ./data
python -m quakelake.cli --start 2026-01-01 --end 2026-11-30 --target s3://BUCKET
"""

import argparse
import logging
from datetime import date

from .pipeline import run
from .storage import open_store


def main() -> None:
    parser = argparse.ArgumentParser(description="Load USGS earthquakes for a date range.")
    parser.add_argument("--start", type=date.fromisoformat, required=True)
    parser.add_argument("--end", type=date.fromisoformat, required=True)
    parser.add_argument("--target", default="./data", help="a folder or s3://bucket")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    for report in run(open_store(args.target), args.start, args.end):
        print(f"{report['month']}: {report['rows']:,} events published")


if __name__ == "__main__":
    main()
