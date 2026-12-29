# Benchmark: raw JSON and Parquet

The same question was asked of both tables for 2026-01 to 2026-11: event count and
strongest magnitude by event type. Times are the median of 3 runs.

| Table | Data scanned | Engine time |
|---|---:|---:|
| raw_events (gzipped JSON) | 11.31 MB | 1,193 ms |
| events (Parquet) | 1.20 MB | 511 ms |

Parquet scanned **89.4% less data**. Both tables gave the same answer.

Athena has a minimum charge per query, so at this size the bill for one query may
not change. The percentage is what matters as the data grows.
