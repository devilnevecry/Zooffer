# Zooffer

**English** · [Русский](README.ru.md)

A greenfield community for dog and cat owners. The focus is consent-based introductions, responsible breeding safeguards and local mutual aid. The candidate is under development. No public launch, real charge, veterinary approval or production operator is claimed.

[Product brief](docs/02-PRODUCT.ru.md) · [Architecture and trust boundaries](docs/05-DECISIONS.md) · [Design](docs/design/README.md) · [Market](docs/01-MARKET.ru.md) · [Engineering requirements](docs/03-ENGINEERING.ru.md) · [Launch assumptions](docs/04-LAUNCH.ru.md) · [Acceptance](ASTRA.ru.md)

![Zooffer public home in Chromium](docs/evidence/home-1440.png)

## Local development

Use Linux or macOS with Bash, Make, Docker Compose v2, Python 3.12, uv 0.13.9 and Node 24 (npm 11). Run `make dev` from the repository root. This creates random local credentials, brings up a PostgreSQL 17 container on loopback 55431, applies checked migrations, compiles the web app and starts FastAPI on 127.0.0.1 port 3000. Check /health and /ready. Stop the foreground server with Ctrl+C. Run `make stop` to stop the databases without removing their volumes. Keep .local private and retain its keys with your database.

Use synthetic information only. Local mail never leaves the machine. There are no seeded accounts, events, payments or businesses. Public information pages are server-rendered. Account access and release gates are separate.

## Verification

Run `make install` and `npx playwright install chromium` if a system Chromium is not available. Run `make verify` for static checks, build, PostgreSQL tests and Chromium. The isolated test database on 55432 is reset by the tests. Do not put user data into it. The test API uses port 3100. Screens are written to artifacts/screens. Run `make schema` after changing API models, `make fmt` to format, and `make audit` for dependency checks. The workflow compares generated files with the commit.

## Local identity and review

Choose **Create a profile** and use a new address ending in .test. Read the one-time code from the indicated file under .local/dev-mail on the server. No code is returned by the API. Complete the profile and opt in only to the desired introductions. The local owner can always view private media. New shared cards await review. The full Telegram browser exercise uses independently signed synthetic data in test mode only.

To review local publications, register a separate synthetic account. Copy its ID from Settings. In a secure operator terminal run `scripts/run dev -m zooffer.operator UUID moderator --reason QA-LOCAL --provision .local/enrollment`. Replace UUID with that account ID. Use a fresh, exclusive filename. Enroll the stored TOTP URI privately, remove the file after enrollment, sign in again and visit /staff. Enrollment invalidates all active sessions. Reviewer, support and admin are distinct roles. Never share the enrollment URI or local mailbox. More in [the design record](docs/05-DECISIONS.md).
