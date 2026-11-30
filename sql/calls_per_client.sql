-- How many inputs did each client send, and when were the first and the last (UTC)?
-- Keys sharing a name are grouped. Refused calls are not counted.
\set ON_ERROR_STOP on

SELECT
    k.client_name,
    count(1) AS calls,
    min(i.created_at) AT TIME ZONE 'UTC' AS first_call,
    max(i.created_at) AT TIME ZONE 'UTC' AS last_call
FROM model_inputs AS i
LEFT JOIN api_keys AS k ON k.id = i.api_key_id
GROUP BY k.client_name
ORDER BY calls DESC, k.client_name;
