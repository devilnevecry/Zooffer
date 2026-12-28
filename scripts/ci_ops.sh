#!/usr/bin/env bash
# Disposable CI only: no real Telegram token, no deployed services.
set -euo pipefail
network="zooffer-ci-net-${GITHUB_RUN_ID:-local}"
db="zooffer-ci-db-${GITHUB_RUN_ID:-local}"
redis="zooffer-ci-redis-${GITHUB_RUN_ID:-local}"
api="zooffer-ci-api-${GITHUB_RUN_ID:-local}"
media="zooffer-ci-media-${GITHUB_RUN_ID:-local}"
tmp="$(mktemp -d)"
cleanup() {
  docker rm -f "$api" "$redis" "$db" >/dev/null 2>&1 || true
  docker volume rm "$media" >/dev/null 2>&1 || true
  docker network rm "$network" >/dev/null 2>&1 || true
  rm -rf "$tmp"
}
trap cleanup EXIT

# CI synthetic placeholders. Never credentials for an external service.
export ZOOFER_DOMAIN=zooffer.invalid ZOOFER_EMAIL=ci@example.invalid
export POSTGRES_PASSWORD=ci-pg-password-only REDIS_PASSWORD=ci-redis-password-only
export SESSION_SECRET=ci-session-secret-only-0123456789abcdef
export SECRET_PEPPER=ci-data-pepper-only-0123456789abcdef
export METRICS_TOKEN=ci-metrics-token-only-0123456789abcdef
export TELEGRAM_BOT_TOKEN=123456:TEST_TOKEN_FOR_UNIT_TESTS_ONLY
export TELEGRAM_BOT_USERNAME=zooffer_test_bot
export TELEGRAM_WEBHOOK_SECRET=ci-webhook-secret-only-0123456789abcdef
export TELEGRAM_STARS_ENABLED=false
docker compose -f infra/compose.prod.yaml config --quiet
docker run --rm -v "$PWD/infra/Caddyfile:/etc/caddy/Caddyfile:ro" \
  -e ZOOFER_DOMAIN -e ZOOFER_EMAIL \
  -e ZOOFER_BACKEND_UPSTREAM=http://backend:8000 \
  -e ZOOFER_BOT_UPSTREAM=http://bot:8081 \
  -e ZOOFER_WEB_UPSTREAM=http://web:3000 \
  caddy:2-alpine caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
docker build -t zooffer-ci:local -f Dockerfile .
docker network create "$network" >/dev/null
docker volume create "$media" >/dev/null
docker run -d --network "$network" --name "$db" --network-alias db \
  -e POSTGRES_USER=zooffer -e POSTGRES_DB=zooffer_test -e POSTGRES_PASSWORD \
  -e POSTGRES_INITDB_ARGS="--locale=C.UTF-8 --encoding=UTF8" postgres:16-alpine >/dev/null
docker run -d --network "$network" --name "$redis" --network-alias redis \
  redis:7.4-alpine redis-server --requirepass "$REDIS_PASSWORD" >/dev/null
for _ in $(seq 1 60); do
  docker exec "$db" pg_isready -U zooffer -d zooffer_test >/dev/null 2>&1 && break
  sleep 1
done
docker exec "$db" pg_isready -U zooffer -d zooffer_test
envargs=(
  -e ENVIRONMENT=prod -e COOKIE_SECURE=true
  -e APP_BASE_URL=https://zooffer.invalid -e API_BASE_URL=https://zooffer.invalid
  -e PUBLIC_API_URL=https://zooffer.invalid -e MEDIA_PUBLIC_BASE_URL=https://zooffer.invalid
  -e "DATABASE_URL=postgresql+asyncpg://zooffer:$POSTGRES_PASSWORD@db:5432/zooffer_test"
  -e "REDIS_URL=redis://:$REDIS_PASSWORD@redis:6379/0"
  -e SESSION_SECRET -e SECRET_PEPPER -e METRICS_TOKEN
  -e TELEGRAM_BOT_TOKEN -e TELEGRAM_BOT_USERNAME -e TELEGRAM_WEBHOOK_SECRET
  -e PAYMENT_PROVIDER=telegram_stars -e TELEGRAM_STARS_ENABLED=false
  -e ENABLE_TELEGRAM=true -e MEDIA_LOCAL_PATH=/data/media
)
docker run --rm --network "$network" --read-only --tmpfs /tmp -v "$media:/data/media" \
  "${envargs[@]}" zooffer-ci:local sh -ec '
    test "$(id -u)" != 0
    touch /data/media/synthetic-health && rm /data/media/synthetic-health
    alembic upgrade head
    python scripts/seed_prod.py
    python scripts/seed_prod.py
  '
# Never start the bot: API health only, fake Telegram token, no real messages or invoices.
docker run -d --network "$network" --name "$api" --read-only --tmpfs /tmp \
  -v "$media:/data/media" "${envargs[@]}" zooffer-ci:local >/dev/null
for _ in $(seq 1 45); do
  docker exec "$api" python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/readyz', timeout=3).read()" >/dev/null 2>&1 && break
  sleep 1
done
docker exec "$api" python -c '
import json, urllib.request
ready=json.load(urllib.request.urlopen("http://127.0.0.1:8000/readyz"))
assert ready["status"]=="ok"
plans=json.load(urllib.request.urlopen("http://127.0.0.1:8000/api/v1/public/plans"))
assert plans
'
# Actual logical backup/restore into a separate test DB. No data from real users.
docker exec "$db" pg_dump -U zooffer -d zooffer_test -Fc --no-owner > "$tmp/zooffer.dump"
test -s "$tmp/zooffer.dump"
docker exec "$db" createdb -U zooffer zooffer_restore_test
docker exec -i "$db" pg_restore -U zooffer -d zooffer_restore_test --no-owner --exit-on-error < "$tmp/zooffer.dump"
original="$(docker exec "$db" psql -U zooffer -d zooffer_test -Atc 'SELECT count(*) FROM plans WHERE is_placeholder_price OR price_kopecks=0')"
restored="$(docker exec "$db" psql -U zooffer -d zooffer_restore_test -Atc 'SELECT count(*) FROM plans WHERE is_placeholder_price OR price_kopecks=0')"
test "$original" = 3
test "$restored" = "$original"
test "$(docker exec "$db" psql -U zooffer -d zooffer_restore_test -Atc 'SELECT count(*) FROM users')" = 0
echo "Container readiness, non-root media access, migrations, seed and disposable backup/restore passed."
