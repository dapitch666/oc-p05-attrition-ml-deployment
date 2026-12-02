# Attrition model deployment

Serving the risk scores of an employee attrition model through an API.

Stack: Python 3.12, uv, FastAPI, CatBoost, SQLAlchemy, PostgreSQL, pytest, Docker Compose,
GitHub Actions.

## Context

This project is part of the OpenClassrooms AI Engineer training program.

Futurisys, a fictional company, wants its machine learning models to be usable through an API.
The model deployed here is the attrition classifier of project 4. It was trained on the HR data
of TechNova Partners, a fictional IT consulting firm, and gives each employee a risk score with
an alert above a threshold.

The project was carried out in four steps:

1. An API that takes the raw employee fields and returns the risk score and the alert.
2. A PostgreSQL database that logs every input and output, with API key authentication.
3. Tests with a coverage report, run by GitHub Actions on every push.
4. A Docker image published at each release and deployed to a test and a prod environment.

## Quick start

The deployment needs Docker, a `docker-compose.yml` and a `.env` file next to it.
The repository itself is not needed.

Download the Compose file from the main branch. It pins the version of the image:

```bash
curl -fsSLO https://raw.githubusercontent.com/dapitch666/oc-p05-attrition-ml-deployment/main/docker-compose.yml
```

Create a `.env` file in the same folder:

```text
APP_ENV=prod
POSTGRES_USER=attrition
POSTGRES_PASSWORD=<password of the database owner>
POSTGRES_DB=attrition
APP_DB_PASSWORD=<password of the application role>
```

Start the services:

```bash
docker compose up -d
```

Three services start in order. `db` is PostgreSQL. `init` runs once, creates the tables,
the application role `attrition_app` and, if the database holds no API key, a first key named
"Initial key". `api` starts when `init` has finished and connects with this role.

Read the first key in the logs of `init`. It is printed once and cannot be recovered:

```bash
docker compose logs init
```

Download the example body:

```bash
curl -fsSLO https://raw.githubusercontent.com/dapitch666/oc-p05-attrition-ml-deployment/main/examples/employee.json
```

Check the API and call it with the key:

```bash
curl http://127.0.0.1:8000/health
curl -X POST http://127.0.0.1:8000/predict \
  -H "X-API-Key: <key>" -H "Content-Type: application/json" \
  -d @employee.json
```

`employee.json` holds the body described in [docs/api.md](docs/api.md#endpoints). Running
`docker compose up -d` again re-runs `init`, which changes nothing and prints no new key.

## Configuration

The variables of `.env`, read by `docker-compose.yml`:

- `APP_ENV`: required, `dev`, `test` or `prod`. The API refuses to start otherwise.
- `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`: the PostgreSQL owner account and the
  database created at the first start. `init` and the key commands use this account.
- `APP_DB_PASSWORD`: password of the application role, which `init` creates or updates.
  The API connects with this role.
- `API_BIND`: interface the API port is published on. The default is `127.0.0.1`. Set it to
  `0.0.0.0` to reach the API from the network, for example on a NAS.
- `API_PORT`: host port of the API. The default is `8000`.

The passwords are inserted into connection URLs: they must not contain `@`, `/` or `:`.
`docker-compose.yml` stops with a message when a required variable is missing.

## Authentication and security

Every call to `/predict` needs an API key in the `X-API-Key` header. Keys are random and only
their SHA-256 hash is stored. The API connects with an application role that can read the keys,
read and add the logged rows, and nothing else, so a flaw cannot modify or delete the stored
rows. The inputs hold sensitive HR fields and must be treated as personal data under the GDPR.
The details are in
[docs/api.md](docs/api.md#authentication-and-security).

## Documentation

- [docs/api.md](docs/api.md): endpoints, API keys, authentication and security.
- [docs/database.md](docs/database.md): schema, examples, SQL queries and analytical needs.
- [docs/model.md](docs/model.md): origin, performance, versioning, retraining and limits of the
  model.
- [docs/deployment.md](docs/deployment.md): image, releases and environments.
- [docs/cloud-deployment.md](docs/cloud-deployment.md): plan for Hugging Face Spaces, not carried
  out.
- [CONTRIBUTING.md](CONTRIBUTING.md): development, tests, project structure and conventions.
- [RELEASE.md](RELEASE.md): release checklist and rollback procedure.
