#!/usr/bin/env bash
set -euo pipefail

decision=${1:-}
revision=${2:-}
name=clinic-booking-api
previous=clinic-booking-api-previous
label='{{index .Config.Labels "org.opencontainers.image.revision"}}'

if [[ $decision != commit && $decision != rollback ]] || [[ ! $revision =~ ^[0-9a-f]{40}$ ]]; then
    echo 'Expected commit or rollback and a full Git revision.' >&2
    exit 1
fi

exec 9>/run/lock/clinic-booking-api-deploy.lock
flock -n 9
if [[ $(docker container inspect --format "$label" "$name") != "$revision" ]]; then
    echo 'The running Clinic revision changed before release verification.' >&2
    exit 1
fi

if [[ $decision == commit ]]; then
    if docker container inspect "$previous" >/dev/null 2>&1; then
        docker rm "$previous" >/dev/null
    fi
    echo "CLINIC_RELEASE_COMMITTED $revision"
    exit 0
fi

prior_revision=
if docker container inspect "$previous" >/dev/null 2>&1; then
    prior_revision=$(docker container inspect --format "$label" "$previous")
    if [[ ! $prior_revision =~ ^[0-9a-f]{40}$ ]]; then
        echo 'The saved Clinic container has no valid revision label.' >&2
        exit 1
    fi
fi

docker rm -f "$name" >/dev/null
if [[ -z $prior_revision ]]; then
    echo 'The failed first release was removed.'
    echo "CLINIC_RELEASE_ROLLED_BACK $revision"
    exit 0
fi

docker rename "$previous" "$name"
docker start "$name" >/dev/null
for attempt in {1..12}; do
    if curl --fail --silent --max-time 5 http://127.0.0.1:8001/health/ready |
        python3 -c 'import json, sys; data = json.load(sys.stdin); sys.exit(data.get("revision") != sys.argv[1] or data.get("status") != "ok")' "$prior_revision" 2>/dev/null; then
        echo "Restored Clinic revision $prior_revision."
        echo "CLINIC_RELEASE_ROLLED_BACK $revision"
        exit 0
    fi
    sleep 2
done
echo 'The restored Clinic container failed local readiness.' >&2
exit 1
