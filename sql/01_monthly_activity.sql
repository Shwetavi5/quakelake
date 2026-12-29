-- How does activity change from month to month?
WITH monthly AS (
    SELECT
        event_month,
        COUNT(*) AS earthquakes,
        SUM(CASE WHEN magnitude >= 5 THEN 1 ELSE 0 END) AS magnitude_5_plus,
        MAX(magnitude) AS strongest
    FROM events
    WHERE event_month >= '2026-01'
      AND event_type = 'earthquake'
    GROUP BY event_month
)
SELECT
    event_month,
    earthquakes,
    earthquakes - LAG(earthquakes) OVER (ORDER BY event_month) AS change_from_previous,
    magnitude_5_plus,
    strongest
FROM monthly
ORDER BY event_month;
