-- How many calls got a 401, a 422 or a 500 per day (UTC), and why?
-- A 422 with errors of two types is counted once under each type.
\set ON_ERROR_STOP on

SELECT
    (e.created_at AT TIME ZONE 'UTC')::date AS day,
    e.status_code,
    r.reason,
    count(DISTINCT e.id) AS calls
FROM api_errors AS e
CROSS JOIN LATERAL (
    -- The detail of a 401 or a 500 is one object, the detail of a 422 is a list of errors.
    SELECT e.detail ->> 'reason' AS reason
    WHERE jsonb_typeof(e.detail) = 'object'
    UNION ALL
    SELECT item ->> 'type'
    FROM jsonb_array_elements(
        CASE WHEN jsonb_typeof(e.detail) = 'array' THEN e.detail ELSE '[]'::jsonb END
    ) AS item
) AS r
GROUP BY day, e.status_code, r.reason
ORDER BY day, e.status_code, r.reason;
