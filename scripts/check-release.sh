#!/usr/bin/env bash
set -euo pipefail

base=${1%/}
revision=$2
api="$base/api/v1"
auth=()
if [[ -n ${CLINIC_SMOKE_TOKEN:-} ]]; then
    auth=(-H "Authorization: Token $CLINIC_SMOKE_TOKEN")
fi

ready() {
    curl --fail --silent --max-time 5 "$base/health/ready" |
        python3 -c 'import json, sys; data = json.load(sys.stdin); sys.exit(data.get("revision") != sys.argv[1] or data.get("status") != "ok")' "$revision"
}

for attempt in {1..12}; do
    if ready 2>/dev/null; then
        break
    fi
    if [[ $attempt == 12 ]]; then
        echo "Clinic revision $revision did not become ready." >&2
        exit 1
    fi
    sleep 2
done

curl --fail --silent --show-error --max-time 10 "$base/health/live" >/dev/null
curl --fail --silent --show-error --max-time 10 "$api/schema" >/dev/null
curl --fail --silent --show-error --max-time 10 "$api/docs" >/dev/null
curl --fail --silent --show-error --max-time 10 \
    "$base/static/drf_spectacular_sidecar/swagger-ui-dist/swagger-ui-bundle.js" >/dev/null
curl --fail --silent --show-error --max-time 10 "${auth[@]}" "$api/doctors" |
    python3 -c 'import json, sys; sys.exit(not any(row["id"] == "00000000-0000-4000-8001-000000000001" for row in json.load(sys.stdin)))'
curl --fail --silent --show-error --max-time 10 "${auth[@]}" "$api/patients" |
    python3 -c 'import json, sys; sys.exit(not any(row["id"] == "00000000-0000-4000-8002-000000000001" for row in json.load(sys.stdin)))'
curl --fail --silent --show-error --max-time 10 "${auth[@]}" \
    "$api/doctors/00000000-0000-4000-8001-000000000001/availability?date=2000-01-01" |
    python3 -c 'import json, sys; sys.exit(json.load(sys.stdin).get("slots") != [])'
echo "Clinic HTTP checks passed for revision $revision."
