# Attrition model deployment

Serves the employee attrition model from project 4 (CatBoost pipeline) behind a FastAPI API.
The API takes the raw employee fields, applies the feature engineering and the model on the
server side, and returns a score and an alert flag. Every input and output is logged in
PostgreSQL. The alert threshold is read from the model metadata (`models/attrition_metadata.json`),
not from the code. Project 5 of the OpenClassrooms AI Engineer course.

Stack: Python 3.12, uv, FastAPI, SQLAlchemy, PostgreSQL, pytest, Docker Compose, GitHub Actions.

## Quick start

The deployment needs Docker, the `docker-compose.yml` of a release and a `.env` file next to it.
The repository itself is not needed.

Download the Compose file of the release, here `v0.9.0`:

```bash
curl -fsSLO https://raw.githubusercontent.com/dapitch666/oc-p05-attrition-ml-deployment/v0.9.0/docker-compose.yml
```

Create a `.env` file in the same folder:

```text
APP_ENV=prod
POSTGRES_USER=attrition
POSTGRES_PASSWORD=<password of the database owner>
POSTGRES_DB=attrition
APP_DB_PASSWORD=<password of the application role>
```

Start the stack:

```bash
docker compose up -d
```

Three services start in order. `db` is PostgreSQL. `init` runs once, creates the tables,
the `attrition_app` role and, if the database holds no API key, a first key named
"Initial key". `api` starts when `init` has finished and connects as `attrition_app`.

Read the first key in the logs of `init`. It is printed once and cannot be recovered:

```bash
docker compose logs init
```

Check the API and call it with the key:

```bash
curl http://127.0.0.1:8000/health
curl -X POST http://127.0.0.1:8000/predict \
  -H "X-API-Key: <key>" -H "Content-Type: application/json" \
  -d @employee.json
```

`employee.json` holds the body described in [docs/api.md](docs/api.md). Running
`docker compose up -d` again re-runs `init`, which changes nothing and prints no new key.

## Configuration

The variables of `.env`, read by `docker-compose.yml`:

- `APP_ENV`: required, `dev`, `test` or `prod`. The API refuses to start otherwise.
- `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`: the PostgreSQL owner account and the
  database created at the first start. `init` and the key commands use this account.
- `APP_DB_PASSWORD`: password of the `attrition_app` role, which `init` creates or updates.
  The API connects with this role.
- `API_BIND`: interface the API port is published on. The default is `127.0.0.1`. Set it to
  `0.0.0.0` to reach the API from the network, for example on a NAS.
- `API_PORT`: host port of the API. The default is `8000`.

The passwords are inserted into connection URLs: they must not contain `@`, `/` or `:`.
`docker-compose.yml` stops with a message when a required variable is missing.

`.env.example` in the repository also lists `DATABASE_URL`, `DATABASE_ADMIN_URL` and
`TEST_DATABASE_URL`. Only development and the tests use them.

## Documentation

- [docs/api.md](docs/api.md): endpoints, API keys, authentication and security.
- [docs/database.md](docs/database.md): schema, examples, SQL queries and analytical needs.
- [docs/deployment.md](docs/deployment.md): image, releases and environments.
- [CONTRIBUTING.md](CONTRIBUTING.md): development, tests, project tree and conventions.
- [RELEASE.md](RELEASE.md): release checklist and rollback procedure.
