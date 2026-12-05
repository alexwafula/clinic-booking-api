# Clinic deployment on Azure

The GitHub `clinic-production` environment permits deployments from `main`. It holds the client, tenant and subscription IDs for the `clinic-booking-github` managed identity, plus the VM name and resource group. Microsoft Entra trusts the GitHub OIDC subject for this repository and environment. The custom role assignment is scoped to the target VM and currently grants VM read access.

## Preflight in GitHub Actions

Run **Clinic Azure delivery** manually on `main` to verify that GitHub can sign in with OIDC and read the target VM. From an authorized Azure operator session, run `scripts/azure-preflight.sh` via Action Run Command to check Docker, the Clinic environment file, the loopback port and reachability to GHCR. A 401 from the registry confirms network reachability.

On 5 December 2026, the operator preflight succeeded. Port 8001 was free and the VM reached GHCR. Docker and the Clinic environment file still need to be provisioned.

Successful `main` CI builds and publishes the image to GHCR. Automatic deployment requires a protected `main` and the repository variable `CLINIC_DEPLOY_ENABLED=true`. GitHub returned HTTP 403 when required checks were configured on this private repository. The current plan needs GitHub Pro for this protection. Once `main` is protected, add `Microsoft.Compute/virtualMachines/runCommand/action` to the existing VM-scoped identity role and complete the VM and HTTPS setup before enabling deployment. Run Command executes with elevated privileges on the shared VM.

## VM and HTTPS setup

- Install Docker Engine on the VM. Use the existing PostgreSQL service on `127.0.0.1:5432` with a dedicated `clinic` database and a dedicated `clinic` login that can migrate that database.
- Create the root-owned `/etc/clinic-booking-api/clinic.env` with mode `0600`. Set `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS` and `POSTGRES_PASSWORD` for Clinic. Keep the file on the VM.
- Authenticate Docker as root to pull the private `ghcr.io/alexwafula/clinic-booking-api` package with a package-read credential. GitHub Actions uses its own job token to publish.
- Configure a Clinic hostname, TLS and its own Nginx route to `http://127.0.0.1:8001`. Set the upstream `Host` and overwrite `X-Forwarded-Proto` with the Nginx request scheme. The container listens on loopback with Linux host networking.
- Set `CLINIC_PUBLIC_URL` and `KRAFTHAUS_HEALTH_URL` in `clinic-production`. Both must be HTTPS URLs. Use a Krafthaus URL that confirms the web service responds without writing data.

## Release and recovery

GitHub publishes the tested revision and passes the exact image digest to Action Run Command. The VM checks the image revision label, migrates and seeds Clinic, then starts the Clinic container. A VM lock serializes releases. If loopback readiness fails, the script attempts to restore the prior container. Keep schema changes compatible with the previous version and plan database recovery separately for migrations that need it.

The workflow checks the revision on the public readiness endpoint, Swagger and an availability request against a seeded doctor, then checks Krafthaus again. If a public HTTPS check fails after loopback readiness, investigate the Nginx and TLS route and use the last compatible image digest if the release must be reverted.

References [Azure OIDC](https://learn.microsoft.com/en-us/azure/developer/github/connect-from-azure-openid-connect) and [Action Run Command](https://learn.microsoft.com/en-us/azure/virtual-machines/linux/run-command).
