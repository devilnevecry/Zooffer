#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
test -f .env || { echo "Run scripts/init-env.sh first" >&2; exit 1; }
docker compose config --quiet
docker compose build --pull
docker compose up -d --wait --wait-timeout 180
docker compose ps
echo "Verify domain/TLS, /api/healthz and /api/readyz, owner gates and backup before inviting users."
