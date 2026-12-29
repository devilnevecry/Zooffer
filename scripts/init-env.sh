#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
if [[ $# -ne 2 ]]; then echo "Usage: $0 example.org operator@example.org" >&2; exit 2; fi
domain=$1
email=$2
[[ $domain =~ ^[a-zA-Z0-9][a-zA-Z0-9.-]+[a-zA-Z0-9]$ && $domain == *.* && $domain != *.invalid ]] || { echo "Use a real DNS hostname" >&2; exit 2; }
[[ $email =~ ^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$ ]] || { echo "Invalid ACME email" >&2; exit 2; }
[[ ! -e .env ]] || { echo ".env already exists; refusing overwrite" >&2; exit 1; }
umask 077
pass=$(openssl rand -hex 32)
secret=$(openssl rand -hex 32)
(set -o noclobber; cat > .env <<EOT
DOMAIN=$domain
ACME_EMAIL=$email
POSTGRES_DB=zooffer
POSTGRES_USER=zooffer
POSTGRES_PASSWORD=$pass
APP_ENV=production
PUBLIC_SIGNUPS_ENABLED=false
BREEDING_MATCH_ENABLED=false
APP_ORIGIN=https://$domain
APP_URL=https://$domain
SUPPORT_URL=https://$domain/support
MEDIA_ROOT=/data/media
TELEGRAM_BOT_TOKEN=
TELEGRAM_WEBHOOK_SECRET=$secret
TELEGRAM_STARS_ENABLED=false
TELEGRAM_REFUNDS_ENABLED=false
STARS_PLUS_XTR=
ADMIN_TOTP_SECRETS='{}'
EOT
)
echo ".env created (0600); edit privately and review launch gates."
