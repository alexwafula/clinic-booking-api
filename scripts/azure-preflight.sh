#!/usr/bin/env bash
set -eu

echo 'Clinic deployment prerequisites'
if command -v docker >/dev/null; then
    docker version --format 'Docker server: {{.Server.Version}}' || echo 'Docker daemon unavailable'
else
    echo 'Docker missing'
fi
if [[ -f /etc/clinic-booking-api/clinic.env ]]; then
    echo 'Clinic environment file present'
else
    echo 'Clinic environment file missing'
fi
if command -v ss >/dev/null; then
    if [[ -n "$(ss -H -ltn 'sport = :8001')" ]]; then
        echo 'Clinic port 8001 is in use'
    else
        echo 'Clinic port 8001 is free'
    fi
fi
if command -v curl >/dev/null; then
    printf 'GHCR connectivity HTTP status: '
    curl --silent --output /dev/null --max-time 8 --write-out '%{http_code}\n' https://ghcr.io/v2/ || true
fi
echo 'CLINIC_PREFLIGHT_COMPLETE'
