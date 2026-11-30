-- What share of the predictions raised an alert, per day (UTC) and per model version?
\set ON_ERROR_STOP on

SELECT
    (created_at AT TIME ZONE 'UTC')::date AS day,
    model_version,
    count(1) AS predictions,
    count(1) FILTER (WHERE alert) AS alerts,
    round(avg(alert::int), 3) AS alert_rate
FROM model_outputs
GROUP BY day, model_version
ORDER BY day, model_version;
