# Contributing

How to set up the development environment, run the tests and follow the project conventions.

## Development

Install the dependencies and the Git hooks, and create the `.env` file from the example:

```bash
uv sync
uv run pre-commit install
cp .env.example .env
```

Fill in the values of `.env`. `DATABASE_URL`, `DATABASE_ADMIN_URL` and `TEST_DATABASE_URL` are
used only by development and the tests. The passwords must keep to the rule of the
[Configuration](README.md#configuration) section, and the passwords in
`DATABASE_ADMIN_URL`, `DATABASE_URL` and `TEST_DATABASE_URL` must match `POSTGRES_PASSWORD` and
`APP_DB_PASSWORD`.

`docker-compose.dev.yml` builds the image from the `Dockerfile` instead of pulling the pinned
tag, and publishes PostgreSQL on `127.0.0.1:5432`. To run the API on the host, start the
database and the `init` step with this override, then start uvicorn. `DATABASE_URL` must point
to the application role, `attrition_app`:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build -d init
uv run --env-file .env uvicorn oc_p05_attrition_ml_deployment.api:app
```

Read the first key with `docker compose logs init`. To run the whole stack with the local
image instead, run `docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build -d`.

The employees table is optional: the API does not need it. To import the project 4 dataset,
put it at `data/employees_cleaned.parquet` (or pass `--data`) and run:

```bash
uv run --env-file .env python scripts/create_db.py
```

The script needs `DATABASE_ADMIN_URL` and `APP_DB_PASSWORD`. It creates the database if it is
missing, runs the same initialisation as `init`, and imports the rows when the table is empty.
It creates no API key. `scripts/train_model.py` retrains the model and rewrites `models/`.

## Tests and coverage

The tests need a PostgreSQL server, for example the one started above, and the `psql` client on
the `PATH` for the tests of the SQL files. They run in the database named in `TEST_DATABASE_URL`,
whose name must end with `_test`. The setup creates it if missing, drops and recreates its tables,
runs `init_database` and points the API at the application role, so the whole suite runs under the
limited rights. Tests that need more, such as `TRUNCATE` or writing keys, use the owner account of
`TEST_DATABASE_URL`, which must therefore connect with that account.

Set `APP_DB_PASSWORD` too. The test setup exits when it is missing. The role is shared by every
database of the same PostgreSQL server, so use the value of `APP_DB_PASSWORD` in `.env`, or the
test run changes the password the API uses.

The CI reads the PostgreSQL passwords of its test job from two repository secrets,
`TEST_POSTGRES_PASSWORD` (owner account) and `TEST_APP_DB_PASSWORD` (application role). Create
both before the workflow runs. The password rule of the [Configuration](README.md#configuration)
section applies to them.

```bash
uv run --env-file .env pytest --cov=oc_p05_attrition_ml_deployment
uv run ruff check .
uv run ruff format --check .
```

The tests cover 98% of the package (the scripts are not measured). They cover the model and the
features, the API (valid and invalid input, missing or revoked key, database failure, error
logging), the key commands, the role rights, the refusal to start with a missing table, the example
scripts and the SQL files. The fixtures are small hand-made data, never real HR data.

The CI (`.github/workflows/ci.yml`) runs on every push with a PostgreSQL 18 service. The `lint`
job runs `ruff check`, `ruff format --check` and the image tag check. The `test` job runs pytest
with the coverage report in the terminal, as `coverage.xml` and as `htmlcov/`, and uploads the
last two as the `coverage-report` artifact. The `docker` job builds the image without
publishing it.

## Project structure

```text
.
├── .dockerignore                 files kept out of the image build context
├── .env.example                  variables of .env, with example values
├── .github/workflows/
│   ├── ci.yml                    lint, tests with coverage, Docker build
│   └── publish.yml               publishes and deploys when a v* tag is pushed
├── .gitignore
├── .pre-commit-config.yaml       ruff hooks and the commit message hook
├── .python-version
├── CONTRIBUTING.md               development, tests, project structure, conventions
├── Dockerfile                    two-stage image build with uv
├── README.md
├── RELEASE.md                    release checklist and rollback procedure
├── docker-compose.dev.yml        local build and published PostgreSQL port
├── docker-compose.yml            the deployment: db, init and api services
├── docs/
│   ├── api.md                    endpoints, API keys, security
│   ├── cloud-deployment.md       plan for Hugging Face Spaces, not carried out
│   ├── database.md               schema, examples, SQL queries
│   ├── deployment.md             image, releases, environments
│   └── model.md                  origin, performance, maintenance of the model
├── examples/
│   ├── employee.json             one request body for a quick test
│   ├── employee_inputs.csv       20 example inputs for the API
│   └── predictions.csv           the same inputs with the answers, exported from the database
├── models/
│   ├── attrition_metadata.json   model version, alert threshold, training parameters
│   └── attrition_pipeline.joblib the saved scikit-learn pipeline
├── pyproject.toml
├── scripts/
│   ├── create_db.py              creates the database and imports the dataset
│   ├── make_examples.py          samples the dataset into example inputs
│   ├── prepare_commit_msg.py     adds the type to commit messages from the branch name
│   ├── send_examples.py          sends example inputs or invalid calls to the API
│   └── train_model.py            retrains the model
├── sql/
│   ├── alert_rate.sql            alert rate per day and model version
│   ├── calls_per_client.sql      calls per client, first and last
│   ├── errors_per_day.sql        401, 422 and 500 per day and reason
│   ├── export_predictions.sql    CSV export of the inputs and outputs
│   ├── inputs_without_output.sql inputs that got no output
│   └── latest_predictions.sql    latest predictions with their inputs
├── src/oc_p05_attrition_ml_deployment/
│   ├── __init__.py
│   ├── api.py                    FastAPI application and endpoints
│   ├── auth.py                   API key creation, lookup, revocation
│   ├── cli.py                    init and key commands
│   ├── dataset.py                validation and import of the employees dataset
│   ├── db.py                     engines, tables, application role, table check
│   ├── features.py               stateless feature engineering
│   ├── model.py                  builds the scikit-learn pipeline (encoders and classifier)
│   ├── models.py                 SQLAlchemy tables
│   └── schemas.py                Pydantic input and output schemas
├── tests/
│   ├── conftest.py
│   ├── test_api.py
│   ├── test_auth.py
│   ├── test_dataset.py
│   ├── test_db.py
│   ├── test_features.py
│   ├── test_init.py
│   ├── test_make_examples.py
│   ├── test_model.py
│   ├── test_send_examples.py
│   └── test_sql.py
└── uv.lock
```

## Conventions

- Branches: `<type>/<short-topic>` (`feat`, `fix`, `test`, `docs`, `ci`, `chore`, `refactor`).
- Commits: `type: description`. The type is added by a hook from the branch name.
- Changes reach `main` through a pull request with a green CI.
