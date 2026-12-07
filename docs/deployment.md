# Clinic deployment on Azure

The GitHub `clinic-production` environment permits deployments from protected `main`. GitHub requires pull requests and the PostgreSQL CI check for merges. The environment holds the client, tenant and subscription IDs for the `clinic-booking-github` managed identity, plus the VM name and resource group. Microsoft Entra trusts the GitHub OIDC subject with the immutable owner and repository IDs and the `clinic-production` environment. The custom role assignment is scoped to the target VM and grants VM read and Action Run Command access.

## Preflight in GitHub Actions

Run **Clinic Azure delivery** manually on `main` to verify GitHub OIDC, VM reads and Action Run Command. The preflight checks Docker, the Clinic environment file, the loopback port and reachability to GHCR. A 401 from the registry confirms network reachability.

Automatic deployment is enabled with `CLINIC_DEPLOY_ENABLED=true`. After a merge passes CI on protected `main`, GitHub Actions publishes the image to GHCR and deploys it by digest. On 5 December 2026, a normal merge deployed revision `e164257` and passed the public HTTPS and Krafthaus checks. [Verified deployment run](https://github.com/alexwafula/clinic-booking-api/actions/runs/47501974465)

Run Command executes with elevated privileges on the shared VM.

## Deployed VM and HTTPS configuration

Clinic serves its separate Nginx site on the VM’s existing Azure hostname, `krafthaus-xhx54fiejsq7c.southafricanorth.cloudapp.azure.com`. Its Let's Encrypt certificate uses the Clinic webroot for HTTP validation and renewal.

- Docker Engine runs the Clinic container. PostgreSQL listens on `127.0.0.1:5432` and has a dedicated `clinic` database and login for migrations and runtime access.
- The root-owned `/etc/clinic-booking-api/clinic.env` uses mode `0600` and holds `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS` and `POSTGRES_PASSWORD` on the VM.
- The VM holds the root-owned registry transport key and certificate in `/etc/clinic-booking-api`. The GitHub environment holds the base64-encoded public certificate in `CLINIC_REGISTRY_CERTIFICATE`. The deploy job encrypts its temporary package-read token with that certificate and sends the envelope through Run Command. The VM decrypts it and pulls the image using a temporary Docker login.
- Clinic’s Nginx site proxies to `http://127.0.0.1:8001`, passes the upstream `Host` and sets `X-Forwarded-Proto` to the request scheme. The container listens on loopback with Linux host networking.
- The `clinic-production` environment sets `CLINIC_PUBLIC_URL` and `KRAFTHAUS_HEALTH_URL` to the public HTTPS endpoints checked on each release.

## Release and recovery

GitHub publishes the tested revision and passes the exact image digest to Action Run Command. The VM checks the image revision label, migrates and seeds Clinic, then starts the Clinic container. A VM lock serializes releases. If loopback readiness fails, the script attempts to restore the prior container. Keep schema changes compatible with the previous version and plan database recovery separately for migrations that need it.

The workflow checks the public revision, Swagger, doctor and patient discovery, and a seeded doctor's availability. It then checks Krafthaus. Until these checks pass, the stopped previous Clinic container remains available. If verification fails, Run Command removes the new container, restores the previous one and checks its local readiness. A failed first release removes the failed container. Database migrations remain applied. A cancelled workflow may require an operator to finalize the pending release using `scripts/azure-release-result.sh`.

The v1 release smoke tests use `/api/v1` for Swagger and the business endpoints. If the VM environment requires authentication, set `CLINIC_SMOKE_TOKEN` as a secret in the protected GitHub `clinic-production` environment before deploying. The default reviewer demo uses anonymous requests. The VM’s single Nginx proxy is the trusted hop for IP-based limits (`CLINIC_NUM_PROXIES=1`).

References [Azure OIDC](https://learn.microsoft.com/en-us/azure/developer/github/connect-from-azure-openid-connect) and [Action Run Command](https://learn.microsoft.com/en-us/azure/virtual-machines/linux/run-command).

## API access and observability

- Set `CLINIC_REQUIRE_AUTHENTICATION=1` to require a provisioned token on business endpoints. Create a separate Django user for each reviewer and run `python manage.py drf_create_token <username>`. In Swagger’s **Authorize** dialog enter `Token <token>` and share credentials privately. Tokens grant access to the shared synthetic records. Real patient records would require patient-level authorization and audit controls.
- Set `CLINIC_READ_RATE` and `CLINIC_WRITE_RATE` to override `120/min` and `30/min`. The file-based cache shares throttle state between workers in one container.
- Set `CLINIC_CORS_ALLOWED_ORIGINS` to a comma-separated list of exact origins, including the scheme and any port. Swagger is served on the API origin. Allowed cross-origin clients can read `X-Request-ID` and `Retry-After`.
- Use `/api/v1/health/live` for process health and `/api/v1/health/ready` for database connectivity and the running revision. Search `docker logs --since 30m clinic-booking-api` for the reported `X-Request-ID`. Structured log entries record the request method, route template, status, and latency.

## Test the release image locally

Run this on Linux or WSL after completing the README setup, migrations, and seeding. Stop the local development server first to free port 8001. The release image uses Linux host networking to reach PostgreSQL on loopback.

```bash
revision=$(git rev-parse HEAD)
docker build --build-arg "VCS_REF=$revision" -t clinic-booking-api:local .
docker run --rm --network host \
  -e DJANGO_SECRET_KEY=local-container-demo-only \
  -e POSTGRES_PASSWORD=clinic-local-only \
  clinic-booking-api:local
```

From a second terminal in the project directory, run `bash scripts/check-release.sh http://127.0.0.1:8001 "$(git rev-parse HEAD)"` to check the revision, Swagger assets, and seeded records.
