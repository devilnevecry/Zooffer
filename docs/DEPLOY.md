# Single-server deployment

Use a supported Linux host with Docker Engine and Compose v2, DNS under the operator's control, TCP 80/443 (optional UDP 443), SSH limited by firewall, disk capacity for database/media and independent backups. Do not expose PostgreSQL or the API service port. Do not deploy before [launch gates](LAUNCH.md) are met.

## Configuration

```sh
./scripts/init-env.sh YOUR_DOMAIN operator@YOUR_DOMAIN
# Edit .env privately. Do not commit.
docker compose config --quiet
./scripts/deploy.sh
```

The helper generates a random hex database password and webhook secret. Keep the password restricted to URL-safe hex if constructing the DSN from Compose. Do not paste secrets into issues, terminal recordings or support chats. .env retains mode 0600. Take off-host encrypted backups; container volumes are not backups.

The backend and migration service share an isolated private database network and an edge network; only Caddy exposes ports. Caddy edge IP 172.29.241.2 is the only proxy address trusted by Uvicorn. If it overlaps with a host network, change **both** Compose edge subnet/address and Uvicorn's trusted proxy argument consistently. Do not set trust to '*'.

Verify TLS, `/api/healthz` and `/api/readyz` on the actual deployment. DNS/ACME, network, hostname, resource limits and actual Telegram device must be tested by the operator. Do not seed synthetic users in production.

## Pilot activation

Production email authentication is intentionally unavailable pending verified email recovery. New Telegram account registration and breeding matchmaking are separately **disabled by default**. In a private staging deployment set `PUBLIC_SIGNUPS_ENABLED=true` to provision the owner, then close public registrations again until terms and privacy documents are approved. Set `BREEDING_MATCH_ENABLED=true` only after responsible-breeding and veterinary/moderation policies have been checked. Existing users can still sign in while new registration is paused. All free safety functions stay separate from paid features.

## Staff onboarding

Register the real owner normally; retrieve their numeric account ID from their own account. Generate a unique Base32 TOTP secret offline (do not paste it into chats or CLI arguments). Store it in the authenticated local `.env` as a single-quoted JSON map, e.g. `ADMIN_TOTP_SECRETS='{"1":"BASE32_PLACEHOLDER"}'` with the actual independently generated value. Recreate the backend after changing environment configuration.

```sh
docker compose run --rm --no-deps migrate python -m app.bootstrap_admin --user-id OWNER_NUMERIC_ID
docker compose up -d backend
```

The staff member must enroll the same secret in a trusted authenticator and verify a fresh TOTP session before accessing admin controls. Do not grant admin to a test account. Do not share secrets or grant staff permissions without operator approval.

## Updates and rollback

1. Record the deployed Git commit and image tags. Keep a known-good image and backup off-host.
2. Put the service in maintenance; `./scripts/backup.sh` briefly stops the backend to capture consistent PG+media data. Backups contain private data; encrypt them before moving.
3. Verify the backup using `./scripts/restore-check.sh /path/to/trusted-backup.tar.gz`. It creates a disposable network-isolated PostgreSQL container and restores into it; it cannot overwrite production.
4. Build/run the new release. Verify readiness, login and all principal flows.
5. For rollback, use the previous tested backend/web code and images **only if schema compatibility is established**. Otherwise stop and restore the verified database+media snapshot to a separate environment, validate and cut over. Never blindly downgrade schema or restore into a running production DB.

Do not remove volumes with `docker compose down -v` on production. On an isolated test installation only this is acceptable.
