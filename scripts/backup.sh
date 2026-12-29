#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
umask 077
dest=${1:-backups}
mkdir -p "$dest"
stamp=$(date -u +%Y%m%dT%H%M%SZ)
tmp=$(mktemp -d "$dest/.partial.XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
# Stop writes before taking both database and media snapshots.
docker compose stop backend
trap 'docker compose start backend >/dev/null || true; rm -rf -- "$tmp"' EXIT
docker compose exec -T db sh -ec 'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB"' > "$tmp/database.dump"
docker compose run --no-deps --rm -T migrate tar -C /data/media -cf - . > "$tmp/media.tar"
docker compose start backend
(cd "$tmp"; sha256sum database.dump media.tar > SHA256SUMS)
tar -C "$tmp" -czf "$dest/zooffer-$stamp.tar.gz" database.dump media.tar SHA256SUMS
chmod 600 "$dest/zooffer-$stamp.tar.gz"
echo "Saved $dest/zooffer-$stamp.tar.gz. Contains private data: encrypt, copy off-host and test restore."
