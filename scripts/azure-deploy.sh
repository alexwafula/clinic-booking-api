#!/usr/bin/env bash
set -euo pipefail

image=${1:-}
revision=${2:-}
registry_user=${3:-}
registry_envelope=${4:-}
name=clinic-booking-api
previous=clinic-booking-api-previous
env_file=/etc/clinic-booking-api/clinic.env
registry_key=/etc/clinic-booking-api/registry-key.pem
registry_certificate=/etc/clinic-booking-api/registry-certificate.pem

if [[ ! $image =~ ^ghcr\.io/alexwafula/clinic-booking-api@sha256:[0-9a-f]{64}$ ||
      ! $revision =~ ^[0-9a-f]{40}$ ]]; then
    echo 'Expected the Clinic GHCR digest and a full Git revision.' >&2
    exit 1
fi
if [[ ! -f $env_file || -L $env_file || $(stat -c '%u:%a' "$env_file") != '0:600' ]]; then
    echo 'Provide the root-owned Clinic environment file with mode 0600.' >&2
    exit 1
fi
if [[ ! -f $registry_key || -L $registry_key || $(stat -c '%u:%a' "$registry_key") != '0:600' ||
      ! -f $registry_certificate || -z $registry_user || -z $registry_envelope ]]; then
    echo 'Clinic needs its registry key, certificate and encrypted job credential.' >&2
    exit 1
fi

# Serialize VM-side runs even if they were started outside GitHub Actions.
exec 9>/run/lock/clinic-booking-api-deploy.lock
flock -n 9
if docker container inspect "$previous" >/dev/null 2>&1; then
    echo 'Inspect the saved Clinic container before running another deployment.' >&2
    exit 1
fi

options=(--network host --env-file "$env_file" --env DJANGO_DEBUG=0
         --env POSTGRES_HOST=127.0.0.1 --env POSTGRES_PORT=5432
         --env POSTGRES_DB=clinic --env POSTGRES_USER=clinic)
pull_release() (
    set -euo pipefail
    registry_config=$(mktemp -d /run/clinic-registry.XXXXXX)
    trap 'rm -f "$registry_config/config.json"; rmdir "$registry_config"' EXIT
    printf '%s' "$registry_envelope" |
        base64 --decode |
        openssl cms -decrypt -binary -inform DER -recip "$registry_certificate" -inkey "$registry_key" |
        docker --config "$registry_config" login ghcr.io --username "$registry_user" --password-stdin
    docker --config "$registry_config" pull "$image"
)
pull_release
if [[ $(docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$image") != "$revision" ]]; then
    echo 'The image revision does not match this release.' >&2
    exit 1
fi

# Only backward-compatible migrations can be followed by automatic container rollback.
docker run --rm "${options[@]}" "$image" python manage.py migrate --noinput
docker run --rm "${options[@]}" "$image" python manage.py seed_demo

restore_previous() {
    local result=$?
    if (( result != 0 )); then
        if [[ $started == yes ]]; then
            docker rm -f "$name" >/dev/null 2>&1 || true
        fi
        if [[ $saved == yes ]]; then
            docker rename "$previous" "$name" && docker start "$name" >/dev/null || true
        fi
    fi
    return "$result"
}
saved=no
started=no
trap restore_previous EXIT
if docker container inspect "$name" >/dev/null 2>&1; then
    docker rename "$name" "$previous"
    saved=yes
    docker stop "$previous" >/dev/null
fi
started=yes
docker run -d --name "$name" --restart unless-stopped "${options[@]}" "$image" >/dev/null

for attempt in {1..12}; do
    if curl --fail --silent --max-time 5 http://127.0.0.1:8001/health/ready |
        python3 -c 'import json, sys; data = json.load(sys.stdin); sys.exit(data.get("revision") != sys.argv[1] or data.get("status") != "ok")' "$revision" 2>/dev/null; then
        trap - EXIT
        # Keep the prior container until the public HTTPS checks pass.
        echo "CLINIC_DEPLOYED $revision"
        exit 0
    fi
    sleep 2
done
echo 'New Clinic container failed readiness.' >&2
exit 1
