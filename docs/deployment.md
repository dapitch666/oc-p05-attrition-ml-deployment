# Deployment

How the image is built, released and deployed to each environment.

## Deployment and releases

The `Dockerfile` builds the image in two stages with uv: the dependencies and the package are
installed in a virtual environment, then copied with the model into a slim Python image that
runs as a non-root user. `.dockerignore` lists the few files allowed in the build context, so
`data/` and `.env` never enter the image. The image is 765 MB, with CatBoost's native library as
its largest part. It stays at this size because bytecode is not compiled, third-party test suites
are removed and `pyarrow` is a development dependency.

The image tag lives in one place, the `x-image` anchor at the top of `docker-compose.yml`, which
the `init` and `api` services both use. It must match the version in `pyproject.toml`: the `lint`
job of the CI fails when they differ.

To release, push a tag `vX.Y.Z` on a commit of `main`. The `publish` workflow runs the CI, and
if it passes, builds the image for `linux/amd64` and publishes
`ghcr.io/dapitch666/oc-p05-attrition-ml-deployment:X.Y.Z`. It fails when the tag differs from the
version in `pyproject.toml` or when the tagged commit is not on `main`. It then redeploys the
test stack, waits for the approval of the prod deployment, redeploys the prod stack and runs the
smoke test (see Environments). Run manually, even on a tag, it runs the CI and builds the image
without pushing or deploying.

To make a release step by step, with the checks and the rollback procedure, follow
[`RELEASE.md`](../RELEASE.md).

## Environments

The diagram shows the path of a change from a feature branch to prod, and where each environment
runs.

```mermaid
flowchart TD
    subgraph machine["Development machine"]
        dev["dev, local build"]
    end
    subgraph github["GitHub"]
        branch["Feature branch, CI on push"]
        pr["Pull request, CI checks"]
        merge["Merge commit on main"]
        tag["Tag vX.Y.Z"]
        subgraph publish["publish workflow"]
            ci["CI"]
            image["Build, push to GHCR"]
            dtest["deploy-test"]
            approval{"Manual approval, prod environment"}
            dprod["deploy-prod"]
            smoke["Smoke test"]
        end
    end
    subgraph nas["NAS"]
        test["test stack"]
        prod["prod stack"]
    end

    dev -->|git push| branch --> pr --> merge --> tag
    tag --> ci --> image --> dtest --> approval --> dprod --> smoke
    dtest -->|webhook| test
    dprod -->|webhook| prod
    smoke -->|GET /health| prod
```

- `dev` runs on the development machine, with the local build of `docker-compose.dev.yml`
  (see [Development](../CONTRIBUTING.md#development)).
- `test` runs on a NAS as a Portainer stack that follows `main`.
- `prod` runs on a NAS as a second Portainer stack that follows `main`.

Each stack sets `APP_ENV` to its environment, which `GET /health` reports. The `publish` workflow
redeploys a NAS stack by calling its Portainer webhook through a proxy: `deploy-test` once the
image is published, then `deploy-prod` after a reviewer approves it.

Create two GitHub environments, `test` and `prod`, and add a required reviewer to `prod`. Each
holds its own values:

- Secret `PORTAINER_WEBHOOK_URL`: the webhook of the stack, as reached through the proxy.
- Secret `HOOK_TOKEN`: the token the workflow sends in the `X-Hook-Token` header.
- Variable `APP_URL` (`prod` only): the base URL of the API, without a trailing slash.

After the prod webhook call, the smoke test requests `$APP_URL/health` every 10 seconds for up
to 5 minutes. It passes when `status` is `ok`, `environment` is `prod` and `version` is the tag
without its leading `v`. Otherwise the job fails and prints the last response. The test stack has
no smoke test: its URL is restricted to the local network, which the GitHub runner cannot reach.

Limits:

- A prod redeploy installs the version that `main` pins at approval time, not necessarily the
  tagged one. The smoke test compares the running version with the tag and fails when they
  differ. Reject a pending approval once a newer release has replaced it.
- When prod already runs the tagged version, for example on a rerun of the workflow, the smoke
  test passes without proving that the redeployment happened.
