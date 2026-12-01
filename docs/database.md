# Database

The database schema, the example data, the SQL queries and the analytical needs.

## Database schema

```mermaid
erDiagram
    api_keys ||--o{ model_inputs : "api_key_id"
    model_inputs ||--o| model_outputs : "input_id"
    api_keys |o--o{ api_errors : "api_key_id"

    api_keys {
        integer id PK
        string client_name
        string key_hash UK
        timestamptz created_at
        timestamptz revoked_at
    }
    model_inputs {
        integer id PK
        timestamptz created_at
        integer api_key_id FK
        smallint age
        integer revenu_mensuel
        smallint nombre_experiences_precedentes
        smallint annees_experience_totale
        smallint annees_dans_l_entreprise
        smallint annees_dans_le_poste_actuel
        smallint annees_depuis_la_derniere_promotion
        smallint annees_sous_responsable_actuel
        smallint satisfaction_employee_environnement
        smallint satisfaction_employee_nature_travail
        smallint satisfaction_employee_equipe
        smallint satisfaction_employee_equilibre_pro_perso
        smallint note_evaluation_precedente
        smallint niveau_education
        smallint augmentation_salaire_precedente
        smallint nombre_participation_pee
        smallint nb_formations_suivies
        smallint distance_domicile_travail
        string frequence_deplacement
        string genre
        string heures_supplementaires
        string statut_marital
        string poste
        string domaine_etude
    }
    model_outputs {
        integer id PK
        integer input_id FK, UK
        float score
        bool alert
        string model_version
        timestamptz created_at
    }
    api_errors {
        integer id PK
        timestamptz created_at
        string method
        string path
        smallint status_code
        integer api_key_id FK
        jsonb detail
    }
    employees {
        integer id_employee PK
        string departement
        smallint niveau_hierarchique_poste
        smallint note_evaluation_actuelle
        bool a_quitte_l_entreprise
        smallint age
        integer revenu_mensuel
        smallint nombre_experiences_precedentes
        smallint annees_experience_totale
        smallint annees_dans_l_entreprise
        smallint annees_dans_le_poste_actuel
        smallint annees_depuis_la_derniere_promotion
        smallint annees_sous_responsable_actuel
        smallint satisfaction_employee_environnement
        smallint satisfaction_employee_nature_travail
        smallint satisfaction_employee_equipe
        smallint satisfaction_employee_equilibre_pro_perso
        smallint note_evaluation_precedente
        smallint niveau_education
        smallint augmentation_salaire_precedente
        smallint nombre_participation_pee
        smallint nb_formations_suivies
        smallint distance_domicile_travail
        string frequence_deplacement
        string genre
        string heures_supplementaires
        string statut_marital
        string poste
        string domaine_etude
    }
```

The tables are defined in `src/oc_p05_attrition_ml_deployment/models.py`. The diagram does not
show the following:

- `key_hash` is the SHA-256 of the key, never the key.
- `input_id` is unique. An input can exist without an output when the call failed after the
  input was stored.
- `api_errors` holds one row per 401, 422 or 500. Its `api_key_id` is empty for a 401, and for a
  422 or a 500 raised before the key was checked.
- `employees` is the project 4 dataset. The API does not use it, the application role cannot
  read it, and only `scripts/create_db.py` fills it. `id_employee` is not generated.

## Examples and queries

`examples/` holds 20 employees and their predictions:

- `employee_inputs.csv`: the input fields of 10 employees who left and 10 who stayed, without
  identifier or outcome.
- `predictions.csv`: the same inputs as logged in PostgreSQL, with the risk score, the alert, the
  model version, the client name and the dates.
- `employee.json`: one request body for a quick test.

The rows come from the project 4 dataset, which is fictional. This sample is versioned on purpose,
while the full dataset stays in `data/`, which git ignores. The sample is drawn from the whole
dataset, training rows included, and half of its employees left: do not read model performance or
an attrition rate from it.

To regenerate the inputs from `data/employees_cleaned.parquet` (or pass `--data`), run:

```bash
uv run python scripts/make_examples.py
```

To send them to a running API, export the key of a client as `API_KEY`. `read` keeps it out of
the shell history:

```bash
read -rs API_KEY && export API_KEY
uv run python scripts/send_examples.py
```

The script posts each row of `examples/employee_inputs.csv` (or `--input`) to
`http://127.0.0.1:8000/predict` (change the base URL with `--url`). It prints the status, the
risk score and the alert of each row, then a summary.

To fill `api_errors` with examples, send invalid calls to the same API:

```bash
uv run python scripts/send_examples.py --errors
```

The script builds each call from the first row of the input file, changed in one field at most,
and prints the status of each call, then a summary:

- no key (401, `missing`).
- an unknown key (401, `invalid`).
- a required field missing (422, `missing`).
- an unknown field (422, `extra_forbidden`).
- a value outside its list (422, `literal_error`).
- inconsistent year counts (422, `value_error`).
- a body that is not valid JSON, sent as `application/json` (422, `json_invalid`).

Rows add up on each run: each reason and error type appears once only if `api_errors` was empty.

The files of `sql/` each answer one question. Run them from the folder of the repository, next
to the running stack, with the owner account:

```bash
docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < sql/alert_rate.sql
```

- `latest_predictions.sql`: the 20 latest predictions with their inputs.
- `alert_rate.sql`: predictions, alerts and alert rate per day and per model version.
- `calls_per_client.sql`: inputs received per client name, with the first and last call.
- `errors_per_day.sql`: calls answered with a 401, a 422 or a 500, per day and per reason or error
  type. A 422 with errors of two types is counted once under each type.
- `inputs_without_output.sql`: inputs stored without an output.
- `export_predictions.sql`: every input with its output and client name, as CSV with a header.

Days and dates are in UTC in the grouped queries, `calls_per_client.sql` and
`inputs_without_output.sql`.

The export holds every row, or those of one client when its name is passed in the `client`
variable. To rebuild `examples/predictions.csv`, create a key named "Examples", send the inputs
with it, then run:

```bash
docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v client=Examples' \
  < sql/export_predictions.sql > examples/predictions.csv
```

The filter is on the name, so it also keeps the rows of earlier keys named "Examples". Revoke the
key once the export is done. An export of real calls holds the sensitive fields described in
[Authentication and security](api.md#authentication-and-security): store it accordingly and do not
commit it.

## Analytical needs

A dashboard on this database would follow the use and the behaviour of the model. It would show the
volume of calls and their split between clients (`calls_per_client.sql`). It would show the alert
rate over time and per model version, to spot a drift or the effect of a new model
(`alert_rate.sql`). It would also show the errors: failed calls by day and reason
(`errors_per_day.sql`) and inputs that got no output (`inputs_without_output.sql`). The latest
predictions and the CSV export serve case by case checks and further data analysis. No dashboard is
built in this project.
