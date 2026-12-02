# Cloud deployment

A plan for deploying the API on Hugging Face Spaces.

## Target

Hugging Face Spaces is the platform the OpenClassrooms brief first planned. This plan is not
carried out or tested: the current deployment stays the one of [deployment.md](deployment.md).

The diagram shows the planned path of a release to the two Spaces and their databases.

```mermaid
flowchart TD
    actions["GitHub Actions"]
    ghcr["GHCR"]
    test["test Space"]
    prod["prod Space"]
    dbtest[("test PostgreSQL, EU region")]
    dbprod[("prod PostgreSQL, EU region")]

    actions -->|publish image| ghcr
    actions -->|commit tag| test
    actions -->|commit tag after approval| prod
    ghcr -->|image pull| test
    ghcr -->|image pull| prod
    test -.->|port 5432 blocked| dbtest
    prod -.->|port 5432 blocked| dbprod
```

## Mapping from the current deployment

### API

Use a Docker Space: one container serving one port, set by `app_port` (7860 by default). Its
Dockerfile starts `FROM` the published GHCR image and runs
`python -m oc_p05_attrition_ml_deployment.cli init`, then, if it succeeds, uvicorn on that port.
It must also move the image's health check from port 8000.

### PostgreSQL

Spaces host no database, so use a managed PostgreSQL outside Hugging Face, in an EU region, where
the owner account can create the application role. Spaces
[only allow outgoing requests](https://huggingface.co/docs/hub/spaces-overview#networking) on
ports 80, 443 and 8080, which blocks the usual PostgreSQL port, 5432. The plan works only if the
database is reachable on an allowed port.

### Secrets

Set `DATABASE_ADMIN_URL`, `APP_DB_PASSWORD` and `DATABASE_URL` as Space secrets, and `APP_ENV` as a
variable, all injected as environment variables at runtime. Unlike today, the API container holds
the owner credentials, and the Space logs show the first API key.

### Environments

Use two Spaces, one for test and one for prod, each with its own database and secrets.

### Deployment

After the image is published, GitHub Actions commits the new tag to the Dockerfile in the Space
repository. A Space is a Git repository and rebuilds on push. Deploy test first, then prod after
the manual approval. This replaces the Portainer webhooks and needs a Hugging Face token.

## GDPR

The inputs hold HR fields. [Storage regions](https://huggingface.co/docs/hub/storage-regions),
including an EU one, are offered only to Team and Enterprise organisations, the default being the
US, and a Space runs in its storage region. Before sending real data, check where the Spaces would
run and whether a data processing agreement (DPA) is needed.

## To check before a real deployment

- Database: an EU provider reachable on port 80, 443 or 8080.
- Compute region: the plan that gives an EU region, and its hardware.
- Pricing: the OpenClassrooms brief says Spaces became paid in September 2026, and creating a
  Docker Space needs a paid plan ([pricing](https://huggingface.co/pricing)).
- Sleep: a Space on free hardware stops when idle.
- Hardware limits: memory, CPU and non-persistent disk.
- Key commands: where to run them with the owner account.

## Alternative

AWS ECS Fargate and Amazon RDS for PostgreSQL in an EU region would follow the same mapping.
With the port restriction and the location of the data, this is the more realistic route for HR
data.
