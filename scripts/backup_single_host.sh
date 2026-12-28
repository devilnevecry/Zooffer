#!/usr/bin/env bash
# Explicit operator-initiated maintenance backup. Never run this blindly on production.
set -euo pipefail
umask 077
if [[ "${1:-}" != "--confirm-maintenance-window" ]]; then
  printf 'Usage: AGE_RECIPIENT=<your public age recipient> BACKUP_DIR=<private dir> %s --confirm-maintenance-window\n' "$0" >&2
  exit 2
fi
: "${AGE_RECIPIENT:?set public age encryption recipient}"
: "${BACKUP_DIR:?set private backup output directory}"
command -v age >/dev/null
command -v docker >/dev/null
root="$(cd "$(dirname "$0")/.." && pwd)"
compose=(docker compose --project-directory "$root/infra" -f "$root/infra/compose.prod.yaml")
[[ -f "$root/infra/.env" ]] || { echo "Missing private infrastructure environment" >&2; exit 2; }
mkdir -p "$BACKUP_DIR"
tmp="$(mktemp -d)"
paused=false
cleanup() {
  if [[ "$paused" == true ]]; then
    # If restarting fails, exit nonzero and alert the operator rather than silently hiding downtime.
    "${compose[@]}" start backend bot || { echo "URGENT: service restart failed" >&2; }
  fi
  rm -rf "$tmp"
}
trap cleanup EXIT HUP INT TERM
# Backup DB and media at one quiescent point. Caddy/DB remain running.
"${compose[@]}" stop backend bot
paused=true
"${compose[@]}" exec -T db pg_dump -U zooffer -d zooffer -Fc --no-owner > "$tmp/database.dump"
test -s "$tmp/database.dump"
# Override the entry point: no API, bot, or Telegram requests from the helper.
"${compose[@]}" run --rm --no-deps -T --entrypoint tar backend -C /data -czf - media > "$tmp/media.tar.gz"
tar -tzf "$tmp/media.tar.gz" >/dev/null
(
  cd "$tmp"
  sha256sum database.dump media.tar.gz > SHA256SUMS
  date -u +%FT%TZ > timestamp.txt
)
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
output="$BACKUP_DIR/zooffer-$stamp.tar.age"
tar -C "$tmp" -cf - database.dump media.tar.gz SHA256SUMS timestamp.txt |
  age -r "$AGE_RECIPIENT" -o "$output.partial"
test -s "$output.partial"
mv "$output.partial" "$output"
"${compose[@]}" start backend bot
paused=false
printf 'Encrypted backup saved: %s\n' "$output"
printf 'Transfer to an authorized off-host encrypted store; verify restore in isolation.\n'
