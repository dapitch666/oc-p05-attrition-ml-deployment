# API reference

The endpoints, the API keys and the security measures of the API.

## Endpoints

`GET /health` is open. It returns the status, the version of the application and the environment,
read from `APP_ENV`:

```json
{"status": "ok", "version": "X.Y.Z", "environment": "prod"}
```

`POST /predict` needs the key in the `X-API-Key` header. The body is the raw employee fields,
for example:

```json
{
  "age": 35,
  "revenu_mensuel": 5000,
  "nombre_experiences_precedentes": 2,
  "annees_experience_totale": 10,
  "annees_dans_l_entreprise": 5,
  "annees_dans_le_poste_actuel": 2,
  "annees_depuis_la_derniere_promotion": 1,
  "annees_sous_responsable_actuel": 2,
  "satisfaction_employee_environnement": 3,
  "satisfaction_employee_nature_travail": 3,
  "satisfaction_employee_equipe": 3,
  "satisfaction_employee_equilibre_pro_perso": 3,
  "note_evaluation_precedente": 3,
  "niveau_education": 3,
  "augmentation_salaire_precedente": 12,
  "nombre_participation_pee": 1,
  "nb_formations_suivies": 2,
  "distance_domicile_travail": 10,
  "frequence_deplacement": "Occasionnel",
  "genre": "F",
  "heures_supplementaires": "Non",
  "statut_marital": "Marié(e)",
  "poste": "Consultant",
  "domaine_etude": "Infra & Cloud"
}
```

The response holds `score`, `alert` and `model_version`. The alert is true when the risk score is
at or above the alert threshold stored with the model.

The risk score is not a calibrated probability: on imbalanced classes, the training setting
`auto_class_weights='SqrtBalanced'` shifts the predicted values. Compare it with the alert
threshold, not with a rate.

The diagram shows the order of a call to `/predict`, where the 401, 422, 500 and 503 leave it, and
that the 401, the 422 and the 500 write to `api_errors` while the 503 does not.

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API
    participant P as PostgreSQL

    C->>A: POST /predict
    break invalid JSON, sent as JSON
        A->>P: write api_errors
        A-->>C: 422
    end
    A->>P: look up the key, if sent
    break key lookup fails
        A-->>C: 503
    end
    break key missing, unknown or revoked
        A->>P: write api_errors
        A-->>C: 401
    end
    break invalid fields
        A->>P: write api_errors
        A-->>C: 422
    end
    A->>P: store the input
    break input not stored
        A-->>C: 503
    end
    A->>A: run the model
    break unexpected error
        A->>P: write api_errors
        A-->>C: 500
    end
    A->>P: store the output
    break output not stored
        A-->>C: 503
    end
    A-->>C: score, alert, model_version
```

The Swagger documentation is served at `/docs`, where the Authorize button takes the key.

## Errors

- 400: a body sent as `application/json` is not valid UTF-8. It is refused before the key check
  and is not logged.
- 401: the key is missing, unknown or revoked. The response has the message
  `Invalid or missing API key.` and a `WWW-Authenticate: APIKey` header.
- 422: the response has the default FastAPI body, a `detail` list with one entry per error, each
  with its location, type, message and the submitted `input`. When a submitted value cannot be sent
  back as JSON (bytes that are not UTF-8, `NaN`, a lone surrogate), the entries have no `input`. A
  body sent as `application/json` that is not valid JSON gives a single entry of type `json_invalid`
  and is refused before the key check, with or without a key. Invalid fields give one entry per
  field, with types such as `missing`, `extra_forbidden` or `literal_error`. An error on the body as
  a whole, such as inconsistent year counts, gives a single entry. The API does not store the input
  of a 422 (see [Authentication and security](#authentication-and-security)), but a client that logs
  its 422 responses stores the submitted HR values.
- 500: an unexpected error. The response has the message `Internal server error.` and the
  exception goes to the application log. When the error occurs while building the features or
  running the model, the input stays stored without an output, which
  [`inputs_without_output.sql`](database.md#examples-and-queries) lists.
- 503: the database cannot be reached, and no prediction is returned.

The key is checked before the fields, so an invalid body sent without a valid key gets a 401. The
401, 422 and 500 responses are logged (see
[Authentication and security](#authentication-and-security)).

## API keys

`init` creates the first key and prints it once in `docker compose logs init` (see
[Quick start](../README.md#quick-start)). It does so only when the `api_keys` table is empty: a
database that already held a key, even a revoked one, never gets a new "Initial key".

The `init` service also runs the key commands. Each command starts a one-off container:

```bash
docker compose run --rm init create-key "Client name"
docker compose run --rm init list-keys
docker compose run --rm init revoke-key <id>
```

`create-key` prints the key once. `list-keys` prints the id, the client, the creation date and
the status, never the hash. After a lockout, `create-key` creates a new key: the commands connect
with the owner account and do not need an API key.

## Authentication and security

- API keys are random, 32 bytes long. Only the SHA-256 hash is stored. The key is shown once.
- Each row of `model_inputs` holds the id of the key that made the call.
- Each 401, 422 and 500 adds a row to `api_errors` with the date, the method, the path, the
  status, the key id when known, and a detail.
  - For a 401, the detail is the reason: `missing`, or `invalid` for an unknown or revoked key.
    The response is the same in both cases.
  - For a 422, the detail lists the location, type and message of each error, with the name of an
    unknown field replaced by `<extra>`.
  - The key id is empty for a 422 when the body is not valid JSON.
  - For a 500, the detail is the class name of the exception, never its message.
- `api_errors` stores neither the keys sent, even hashed, nor the submitted values: nothing the
  client typed in the headers or the body is kept there.
- A failure to log an error is written to the application log and does not change the
  response. The 503 responses are not logged in the database.
- The API connects with the application role, `attrition_app`. It has `SELECT` on `api_keys`,
  `SELECT` and `INSERT` on `model_inputs`, `model_outputs` and `api_errors`, and no other table
  right: no `UPDATE`, `DELETE` or `CREATE`, and no access to `employees`. A flaw in the API
  therefore cannot modify or delete stored rows, logs and keys included, but could still add rows.
- The owner account is used only by `init` and by the key commands.
- `init` revokes every right of the role on the tables before granting the ones above, so running
  it again also removes a right granted by mistake.
- The API does not create tables. At startup it checks that they exist and stops with a message
  that points to the `init` step when one is missing.
- Secrets come from the environment. `.env` is not versioned, and `data/` is git-ignored.
- `GET /health` exposes the application version without authentication.
- The API has no rate limiting and every 401, 422 and 500 writes a row, so a flood of bad keys,
  malformed requests or failing calls grows `api_errors`. Rate limiting and a purge of old rows are
  left as improvements.

The `model_inputs` table holds sensitive HR fields in clear, such as gender, marital status,
income and age. It holds no employee identifier, but a combination of fields can still single out a
person: treat the table as personal data under the GDPR. Its purpose is to trace the model calls.
The API refuses unknown fields, so a client cannot add other data to it. The operator must set the
retention period and the access to the database, and purge the tables accordingly: the code deletes
nothing. The same retention rule covers `api_errors`, which holds no HR value.
