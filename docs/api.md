# API reference

The endpoints, the API keys and the security measures of the API.

## Endpoints

`GET /health` is open. It returns the status, the version of the application, read from the
package metadata, and the environment, read from `APP_ENV`:

```json
{"status": "ok", "version": "0.9.0", "environment": "prod"}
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

The response holds `score`, `alert` and `model_version`. The alert is true when the score is at
or above the threshold stored with the model. The score is not a calibrated probability: the
classes are imbalanced and the model was trained with `auto_class_weights='SqrtBalanced'`, which
shifts the predicted values, as in project 4. Compare it with the threshold, not with a rate.

Invalid fields get a 422. A missing, unknown or revoked key gets a 401 with the message
`Invalid or missing API key.` and a `WWW-Authenticate: APIKey` header. If the database cannot be
reached, the answer is a 503 and no prediction is returned. The Swagger documentation is served
at `/docs`, where the Authorize button takes the key.

The 401 and 422 responses are logged in the `api_errors` table. The key is checked before the
fields are validated, so an invalid body sent without a valid key gets a 401. A body that is not
valid JSON is refused before the key is checked: it gets a 422, with or without a key.

## API keys

The first key is created by `init` and printed in `docker compose logs init`. `init` creates it
only when the `api_keys` table is empty. A database that already held a key, even a revoked
one, never gets a new "Initial key".

The `init` service also runs the key commands. Each command starts a one-off container:

```bash
docker compose run --rm init create-key "Client name"
docker compose run --rm init list-keys
docker compose run --rm init revoke-key <id>
```

`create-key` prints the key once. `list-keys` prints the id, the client, the creation date and
the status, never the hash. `revoke-key` returns exit code 1 when the id is unknown or already
revoked. After a lockout, `create-key` creates a new key: the commands connect with the owner
account and do not need an API key.

## Authentication and security

- API keys are random, 32 bytes long. Only the SHA-256 hash is stored. The key is shown once.
- Each row of `model_inputs` holds the id of the key that made the call.
- Each 401 and 422 adds a row to `api_errors` with the date, the method, the path, the status,
  the key id when known, and a detail.
  - For a 401, the detail is the reason: `missing`, or `invalid` for an unknown or revoked key.
    The response is the same in both cases.
  - For a 422, the detail lists the location, type and message of each error. The name of an
    unknown field is replaced by `<extra>`. The key id is empty when the body is not valid JSON.
- Neither the keys sent, even hashed, nor the submitted values are stored in `api_errors`:
  nothing the client typed in the headers or the body is kept there.
- A failure to log an error is written to the application log and does not change the
  response. The 503 responses are not logged in the database.
- The API connects as `attrition_app`. The role has `SELECT` on `api_keys`, `SELECT` and `INSERT`
  on `model_inputs`, `model_outputs` and `api_errors` (`SELECT` is needed by
  `INSERT ... RETURNING`), and `USAGE` on the sequences of these three tables. It also has
  `CONNECT` on the database and `USAGE` on the schema `public`. It has nothing else: no
  `UPDATE`, no `DELETE`, no `CREATE`, and no access to `employees`. A flaw in the API therefore
  cannot modify or delete the rows already stored, logs and keys included. It could still add
  rows.
- The owner account is used only by `init` and by the key commands.
- `init` revokes every right of the role on the tables before it grants the list above, so
  running it again also removes a right granted by mistake.
- The API does not create tables. At startup it checks that they exist and stops with a message
  that points to the `init` step when one is missing.
- Secrets come from the environment. `.env` is not versioned, and `data/` is git-ignored.
- `GET /health` exposes the application version without authentication.
- The API has no rate limiting and every 401 and 422 writes a row, so a flood of bad keys or
  malformed requests grows `api_errors`. Rate limiting and a purge of old rows are left as
  improvements.

The `model_inputs` table holds sensitive HR fields in clear: gender, marital status, income,
age and others. It holds no employee identifier, but the combination of fields can still single
out a person, so treat the table as personal data under the GDPR. The purpose is to keep a trace
of the model calls. Send only the fields the model needs, as the API requires. The `api_errors`
table holds no HR value, and the same retention rule covers it. The retention period and the
access to the database are left to the operator, who must set them and purge the tables
accordingly. The code does not delete anything.
