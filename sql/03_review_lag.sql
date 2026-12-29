-- How long after an event is its record last changed? This is the reason the
-- daily run reloads several days instead of only yesterday.
SELECT
    review_status,
    COUNT(*) AS events,
    ROUND(AVG(date_diff('hour', event_time, updated_time)), 1) AS average_hours_to_last_update,
    SUM(CASE WHEN date_diff('hour', event_time, updated_time) > 168 THEN 1 ELSE 0 END)
        AS changed_after_7_days
FROM events
WHERE event_month >= '2026-01'
GROUP BY review_status
ORDER BY events DESC;
