# Recommended production deployment

Use the single-host Compose stack for the launch pilot. A dedicated Linux server avoids relying
on a home PC remaining online. No server is purchased or deployed by this repository.
A separate older split-host PC/VPS topology is retained for operators who already use it;
that option requires explicit private tunnel/firewall configuration and is not the recommended pilot.

```text
Internet -> Caddy :80/:443 (TLS)
             ├── /api/* and /media/* -> FastAPI (non-root)
             ├── /telegram/webhook   -> Telegram bot (non-root)
             └── /                    -> Next.js
                   ├── PostgreSQL (private network)
                   ├── Redis (private network)
                   └── media volume
```

## Prerequisites

- Linux server with Docker Engine and Compose v2, DNS domain controlled by the owner.
- A Telegram bot created by the owner using BotFather, actual token kept in a secret store.
- Private firewall (SSH limited as appropriate, only public TCP 80/443 and optional UDP 443).
- Sufficient disk for database, media, build cache and encrypted backups.
- Completed legal/operator details and launch checklist in [LAUNCH_READINESS.md](LAUNCH_READINESS.md).

## Configure

```sh
git clone https://github.com/l0s33r/Zooffer.git
cd Zooffer
cp infra/single-host.env.example infra/.env
chmod 600 infra/.env
# Edit privately, never paste secrets into a commit or issue.
python -c 'import secrets; print(secrets.token_urlsafe(48))'
```

Generate independent URL-safe values for POSTGRES_PASSWORD, REDIS_PASSWORD, SESSION_SECRET,
SECRET_PEPPER, METRICS_TOKEN, TELEGRAM_WEBHOOK_SECRET. Preserve SECRET_PEPPER securely:
it encrypts private data and cannot simply be regenerated after a restore.

Fill real domain, ACME contact, bot token/username and optional channel. Keep
`TELEGRAM_STARS_ENABLED=false`, `ENABLE_ANIMAL_COMMERCIAL_LISTINGS=false` and
`ENABLE_MARKET_ORDERS=false`. Use the actual checked-out Git SHA as IMAGE_TAG.
Never expose PostgreSQL/Redis or the backend/bot application port to the internet.

The Caddy service uses a fixed trusted proxy address 172.29.240.2 on an isolated edge
network; backend trusts only that peer for forwarded client IP. If this subnet collides
with an existing local network, change both the edge subnet and FORWARDED_ALLOW_IPS
consistently. Never set trusted proxies to "*".

## Stage before launch

```sh
docker compose -f infra/compose.prod.yaml --env-file infra/.env config --quiet
docker compose -f infra/compose.prod.yaml --env-file infra/.env up -d --build db redis migrate backend
docker compose -f infra/compose.prod.yaml --env-file infra/.env ps
docker compose -f infra/compose.prod.yaml --env-file infra/.env logs --tail=100 migrate backend
```

The one-shot migration service applies Alembic then idempotently seeds dictionaries and
unapproved price placeholders. It creates no demo users/listings. The backend waits for successful
migration; healthy readiness checks require Postgres and Redis. Test-mode CI runs this path
without real bot calls. Do not run a demo seed in production.

Once actual domain and owner credentials are configured, start the remaining services:

```sh
docker compose -f infra/compose.prod.yaml --env-file infra/.env up -d --build
curl -fsS https://YOUR-DOMAIN/api/healthz
curl -fsS https://YOUR-DOMAIN/api/readyz
```

Caddy obtains TLS for your DNS domain. Bots run webhook mode; only authentic secret-header
updates reach the Telegram route, with critical payment deliveries acknowledged after processing.
Start/configure the live bot only on your own approved deployment.

## Owner onboarding

BotFather: set the website login domain and Mini App URL `https://YOUR-DOMAIN/tg`.
Send /start and explicitly accept the versioned rules/privacy and adult declaration.
The website and Mini App share the same account. Create the first staff administrator using
a one-time bootstrap secret set privately in the environment, then remove the secret:

```sh
docker compose -f infra/compose.prod.yaml --env-file infra/.env run --rm backend \
  python scripts/bootstrap_admin.py --telegram-id YOUR_NUMERIC_ID
```

Enable TOTP in settings; admin routes require a freshly verified MFA session, not simply an
enrolled factor or Telegram login. Never grant staff access to a third party just for testing.

## Approve commercial prices

After the owner approves pricing and legal/refund/support requirements, set actual integer XTR
prices explicitly. This action is not part of a regular deploy:

```sh
docker compose -f infra/compose.prod.yaml --env-file infra/.env run --rm backend \
  python scripts/seed_prod.py --approve-prices --stars-plus OWNER_APPROVED_XTR \
  --stars-premium OWNER_APPROVED_HIGHER_XTR
```

Only after staging verification set TELEGRAM_STARS_ENABLED=true and recreate backend/bot.
Use an owner-operated authorized Telegram test purchase/refund; this repository never initiates
a real payment in automated tests. Verify one charge, one entitlement, correct cancellation
and refund with admin reconciliation. Keep crypto/card paths disabled in Telegram.
Do not claim recurring automatic billing; renewal is manual.

## Backup, update, rollback

See [RUNBOOK.md](RUNBOOK.md). Before an update create a verified encrypted DB+media backup
and retain the previous image tag. Use a maintenance window. Do not blindly downgrade schema or
restore over an active production database.

## Existing split-host deployment

`infra/compose.prod.pc.yaml` + `infra/compose.prod.vps.yaml` are retained. A private tunnel
must route API and webhook; bind host ports only to trusted tunnel/firewall scope and explicitly
set TRUSTED_PROXY_IPS to the trusted proxy address, never "*". Polling is allowed for local
development/nonmonetized testing only; production Stars requires webhook mode. Keep the same
public HTTPS domain and private secret controls. Use single-host deployment for a new installation.
