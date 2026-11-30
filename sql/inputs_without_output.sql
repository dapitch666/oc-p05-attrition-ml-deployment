-- Which inputs were stored without an output? A call still in progress also appears here.
\set ON_ERROR_STOP on

SELECT
    i.id AS input_id,
    i.created_at AT TIME ZONE 'UTC' AS received_at,
    k.client_name
FROM model_inputs AS i
LEFT JOIN model_outputs AS o ON o.input_id = i.id
LEFT JOIN api_keys AS k ON k.id = i.api_key_id
WHERE o.id IS NULL
ORDER BY i.id;
