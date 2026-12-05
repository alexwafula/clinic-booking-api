# Clinic deployment on Azure

The GitHub `clinic-production` environment permits deployments from protected `main`. GitHub requires pull requests and the PostgreSQL CI check for merges. The environment holds the client, tenant and subscription IDs for the `clinic-booking-github` managed identity, plus the VM name and resource group. Microsoft Entra trusts the GitHub OIDC subject with the immutable owner and repository IDs and the `clinic-production` environment. The custom role assignment is scoped to the target VM and grants VM read and Action Run Command access.

## Preflight in GitHub Actions

Run **Clinic Azure delivery** manually on `main` to verify GitHub OIDC, VM reads and Action Run Command. The preflight checks Docker, the Clinic environment file, the loopback port and reachability to GHCR. A 401 from the registry confirms network reachability.

On 5 December 2026, the operator preflight succeeded. Port 8001 was free and the VM reached GHCR. Docker and the Clinic environment file still need to be provisioned.

Successful `main` CI builds and publishes the image to GHCR. Automatic deployment requires a protected `main` and the repository variable `CLINIC_DEPLOY_ENABLED=true`. Complete the VM and HTTPS setup before enabling it. Run Command executes with elevated privileges on the shared VM.

## VM and HTTPS setup

Clinic serves its separate Nginx site on the VM’s existing Azure hostname, `krafthaus-xhx54fiejsq7c.southafricanorth.cloudapp.azure.com`. Its Let's Encrypt certificate uses the Clinic webroot for HTTP validation and renewal.

- Install Docker Engine on the VM. Use the existing PostgreSQL service on `127.0.0.1:5432` with a dedicated `clinic` database and a dedicated `clinic` login that can migrate that database.
- Create the root-owned `/etc/clinic-booking-api/clinic.env` with mode `0600`. Set `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS` and `POSTGRES_PASSWORD` for Clinic. Keep the file on the VM.
- Generate a root-owned registry transport key and certificate in `/etc/clinic-booking-api`. Set `CLINIC_REGISTRY_CERTIFICATE` to the base64-encoded public certificate in the GitHub environment. The deploy job encrypts its temporary package-read token with that certificate and sends the envelope through Run Command. The VM decrypts it and pulls the image using a temporary Docker login.
- Configure a Clinic hostname, TLS and its own Nginx route to `http://127.0.0.1:8001`. Set the upstream `Host` and overwrite `X-Forwarded-Proto` with the Nginx request scheme. The container listens on loopback with Linux host networking.
- Set `CLINIC_PUBLIC_URL` and `KRAFTHAUS_HEALTH_URL` in `clinic-production`. Both must be HTTPS URLs. Use a Krafthaus URL that confirms the web service responds without writing data.

## Release and recovery

GitHub publishes the tested revision and passes the exact image digest to Action Run Command. The VM checks the image revision label, migrates and seeds Clinic, then starts the Clinic container. A VM lock serializes releases. If loopback readiness fails, the script attempts to restore the prior container. Keep schema changes compatible with the previous version and plan database recovery separately for migrations that need it.

The workflow checks the public revision, Swagger, doctor and patient discovery, and a seeded doctor's availability. It then checks Krafthaus. Until these checks pass, the stopped previous Clinic container remains available. If verification fails, Run Command removes the new container, restores the previous one and checks its local readiness. A failed first release removes the failed container. Database migrations remain applied. A cancelled workflow may require an operator to finalize the pending release using `scripts/azure-release-result.sh`.

References [Azure OIDC](https://learn.microsoft.com/en-us/azure/developer/github/connect-from-azure-openid-connect) and [Action Run Command](https://learn.microsoft.com/en-us/azure/virtual-machines/linux/run-command).
