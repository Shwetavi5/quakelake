-- The strongest earthquake in each region, for the 20 strongest regions.
WITH ranked AS (
    SELECT
        region,
        place,
        event_time,
        magnitude,
        depth_km,
        ROW_NUMBER() OVER (
            PARTITION BY region
            ORDER BY magnitude DESC, event_time DESC
        ) AS strength_rank
    FROM events
    WHERE event_month >= '2026-01'
      AND event_type = 'earthquake'
      AND magnitude IS NOT NULL
)
SELECT region, place, event_time, magnitude, depth_km
FROM ranked
WHERE strength_rank = 1
ORDER BY magnitude DESC, region
LIMIT 20;
