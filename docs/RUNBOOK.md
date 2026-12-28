# Runbook

Status: local development procedures are verified. Production images, compose files and Caddy
configuration are committed; the first real deploy still needs domain, DNS, VPS and tunnel values
(see `docs/DEPLOY.md`). Never run these commands against production without a backup and a change
window.

## Local development

```powershell
docker compose -f compose.dev.yaml up -d
$env:PYTHONPATH='backend'
.venv\Scripts\python -m alembic -c backend\alembic.ini upgrade head
.venv\Scripts\python -m uvicorn zooffer.main:app --host 127.0.0.1 --port 8000
```

Website:

```powershell
cd web
npm install
npm run dev
```

Health checks:

```powershell
curl http://127.0.0.1:8000/healthz
curl http://127.0.0.1:8000/readyz
```

## Tests

```powershell
$env:PYTHONPATH='backend'
.venv\Scripts\python -m pytest backend\tests -q

$env:PYTHONPATH='backend;bot'
.venv\Scripts\python -m ruff check backend scripts bot

cd web
npm run typecheck
npm run lint
npm run build
```

## Database migrations

Apply:

```powershell
$env:PYTHONPATH='backend'
.venv\Scripts\python -m alembic -c backend\alembic.ini upgrade head
```

Rollback one revision (only with a verified backup):

```powershell
.venv\Scripts\python -m alembic -c backend\alembic.ini downgrade -1
```

Never edit an applied migration; add a new one.

## Backups and restore

Use the explicit maintenance script for the recommended single-host deployment:

```sh
AGE_RECIPIENT=YOUR_PUBLIC_AGE_RECIPIENT BACKUP_DIR=/private/zooffer-backups \
  bash scripts/backup_single_host.sh --confirm-maintenance-window
```

Install age locally and keep the private decryption key separate, never in Git. The script
requires explicit maintenance-window confirmation, pauses backend/bot, takes a logical
PostgreSQL dump and media archive, checksums them, encrypts the bundle, restarts services.
Retain independent secure recovery copies of SECRET_PEPPER and the encryption key, not in the
plain database dump. Move encrypted backups to an owner-authorised off-host location.
Storage region, access policy and retention require legal review; do not use a public bucket.

Restore drill: decrypt to a private temporary directory, verify SHA256SUMS, use a separate
isolated PostgreSQL database and empty media volume. Apply migration and verify row counts,
sample media checksum, login and readiness; never restore over active production as a drill.
CI runs a synthetic PostgreSQL pg_dump/pg_restore round trip using the actual Docker image.
Run a separate drill against the owner's encrypted backup before launch; CI is not proof of
real off-host backup recoverability.

## Deploy

Follow [DEPLOY.md](DEPLOY.md) single-host instructions. Use immutable image tags, validate
config, migrate before backend, keep paid/commerce features disabled until launch checks.
A fresh deployment needs real domain, bot/token, owner credentials, legal and moderation review.
No production deployment is performed by CI.

## Rollback

1. Stop new containers.
2. Restore the previous image tag.
3. If the schema changed, restore the pre-deploy database dump (do not blindly downgrade in
   production).
4. Re-run health checks and a smoke test.
5. Record the incident and the rollback reason.

## Incident response

1. **Detect:** alert on 5xx rate, webhook errors, failed logins, payment reconciliation mismatch.
2. **Contain:** revoke sessions (`auth_sessions`), rotate the affected secret, disable the provider
   in config if payments are involved.
3. **Assess:** identify affected users/data from audit logs; preserve logs.
4. **Notify:** follow the approved Federal Law No. 152-FZ breach procedure and legal advice.
5. **Recover:** patch, test, redeploy, verify reconciliation.
6. **Review:** write a post-mortem with timeline and preventive actions.

## Secret rotation

| Secret | Steps |
|---|---|
| `SESSION_SECRET` | Rotating invalidates all sessions (acceptable); deploy and force re-login |
| `SECRET_PEPPER` | **Danger:** it encrypts private data and signs tokens. Requires a migration/re-encryption plan; do not rotate casually |
| `TELEGRAM_BOT_TOKEN` | Revoke in BotFather, set the new token, restart the bot, re-register the webhook |
| `TELEGRAM_WEBHOOK_SECRET` | Set a new value, restart, call `setWebhook` with the new secret |
| Robokassa passwords | Rotate in the merchant cabinet, update the secret store, restart backend |
| `METRICS_TOKEN` | Generate a new value, update Prometheus scrape config, restart backend |

## Reconciliation and support

- `GET /api/v1/admin/payments-reconcile` shows paid orders vs active subscriptions.
- Investigate `paid_without_subscription` and `subscription_without_payment` before granting or
  revoking anything.
- Refunds require superadmin + MFA. Stars refunds durably track uncertain outcomes and retain
  other paid periods. Review pending refunds/receipts before retrying any external operation.
- Support replies create an in-app notification for the ticket owner.

## Known operational gaps

- First production deploy (domain, DNS, TLS, tunnel) has not been executed yet.
- No durable bot update queue (Telegram retries cover the normal case).
- No automated backup job or executed restore drill.
- Telegram Stars receipts are provided by Telegram; no separate fiscalisation integration.
- Legal pages contain `<...>` placeholders for the self-employed operator details.
