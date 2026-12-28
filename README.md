<p align="center">
  <img src="docs/assets/logo.svg" width="320" alt="Zooffer">
</p>

# Zooffer

Logos: [light version](docs/assets/logo.svg) · [dark version](docs/assets/logo-dark.svg) · [icon](docs/assets/logo-icon.svg)

[![CI](https://github.com/l0s33r/Zooffer/actions/workflows/ci.yml/badge.svg)](https://github.com/l0s33r/Zooffer/actions/workflows/ci.yml)
[![version](https://img.shields.io/github/v/tag/l0s33r/Zooffer?label=version&sort=semver)](https://github.com/l0s33r/Zooffer/tags)
[![licence](https://img.shields.io/badge/licence-proprietary-00539c)](LICENSE)

Zooffer is a Russian-language platform for finding animals, posting listings, mutual matching, and private messaging. A single FastAPI backend serves the Next.js website, Telegram bot, and Telegram Mini App.

Privacy is enforced at the schema level: other users see a public name, an optional surname, or the localized label for "Owner" — never contact details, internal identifiers, Telegram IDs or usernames, photos, or online status.

This is a local build. Core functionality has been implemented and tested on PostgreSQL. External integrations requiring credentials and infrastructure (live Telegram, real payments, email delivery, production hosting, and object storage) are tracked separately as blockers. Nothing is claimed to work unless it has actually been run.

## Features

### Discovery and matching
- Five listing purposes, full-text search, filtering, and keyset pagination
- A swipe feed and a shared daily quota across the website, bot, and Mini App
- A match is created only after mutual likes, within a single transaction

Mutual match flow (one transaction, with no partial states):

```mermaid
sequenceDiagram
    participant A as User A
    participant API as FastAPI
    participant DB as PostgreSQL + Redis
    A->>API: Swipe right on listing B
    API->>DB: Check daily quota shared by website, bot, and Mini App
    API->>DB: Record like and check for reciprocal like from B
    alt Mutual like exists
        API->>DB: Create match in the same transaction
        API-->>A: Match + access to the conversation on explicit request
    else No mutual like
        API-->>A: Like recorded, no match created
    end
```

### Listings and animal profiles
- Listing creation wizard with resume support
- Animal profiles
- Photo pipeline: content validation, size limits, and EXIF removal
- Moderation queue and report handling

### Private messaging
- Conversations are opened only through an explicit request, not a like
- Blocking, reporting, notification preferences, and quiet hours

### Accounts and privacy
- Password and Telegram sign-in
- Email verification and password reset
- Sessions with HMAC-hashed tokens, plus CSRF protection
- MFA for staff
- Account deletion and data export

### Administration
- Moderation, reports, users, support tickets, and audit log
- Settings, payment orders, refunds, and permission management
- Every endpoint requires RBAC and a verified MFA session

### Billing
- A `PaymentProvider` interface with a deterministic fake provider for development
- Server-controlled prices, signed webhooks, and idempotent event processing
- Subscription cancellation with access retained until the end of the period
- YooKassa and Telegram Stars are disabled until real credentials are available

| Search | Listing |
|---|---|
| ![Search with filters](docs/assets/search.webp) | ![Listing card](docs/assets/listing.webp) |

| Subscription | Admin payments | Mini App |
|---|---|---|
| ![Subscription management](docs/assets/subscription.webp) | ![Admin payments](docs/assets/admin-payments.webp) | ![Telegram Mini App](docs/assets/miniapp.webp) |

## Architecture

```mermaid
flowchart LR
  subgraph Clients
    W[Next.js website<br/>SSR + app]
    M[Telegram Mini App<br/>/tg routes]
    B[Telegram bot<br/>aiogram 3]
  end
  A[FastAPI API<br/>shared service layer]
  DB[(PostgreSQL 16)]
  R[(Redis 7)]
  FS[(Local media<br/>dev only)]
  T[Telegram Bot API]
  Y[YooKassa<br/>adapter, blocked]
  W --> A
  M --> A
  B --> A
  A --> DB
  A --> R
  A --> FS
  A --> T
  A -.-> Y
```

The bot uses the same domain services as the website and Mini App, rather than duplicating business rules. The website and Mini App call the HTTP API. All authoritative state lives in PostgreSQL; clients hold no critical state. There is no SQLite fallback.

## Technology stack

| Layer | Technologies |
|---|---|
| Backend | Python 3.12, FastAPI 0.115, SQLAlchemy 2 (async), Alembic, PostgreSQL 16 |
| Cache and rate limits | Redis 7 (with a local fallback for a single development process) |
| Website and Mini App | Next.js 16 App Router, React 19, TypeScript, global CSS |
| Bot | aiogram 3, signed callbacks, webhook or long-polling |
| Tests | pytest + httpx ASGI, separate PostgreSQL test database |
| CI | GitHub Actions: ruff, mypy, pytest, tsc, ESLint, build, bandit, gitleaks |

## Project structure

```text
backend/   FastAPI application, SQLAlchemy models, Alembic migrations, tests
bot/       aiogram bot, signed callbacks, notification worker
web/       Next.js website and /tg Mini App
docs/      architecture, ADRs, privacy, payments, runbook, evidence
infra/     PostgreSQL initialization script for local Compose
scripts/   demo data seeding, local CI, operational utilities
legacy/    read-only reference material, gitignored, not imported
```

## Quick start (Windows, local)

1. Start PostgreSQL and Redis:
   ```powershell
   docker compose -f compose.dev.yaml up -d
   ```

2. Copy `.env.example` to `.env` and set local secrets. `.env` is gitignored.

3. Install dependencies and apply migrations:
   ```powershell
   .venv\Scripts\python -m pip install -e "backend[dev]"
   $env:PYTHONPATH='backend'
   .venv\Scripts\python -m alembic -c backend\alembic.ini upgrade head
   ```

4. Seed demo data (optional). The demo account password is set locally
   through an environment variable and is not stored in the repository:
   ```powershell
   $env:PYTHONPATH='backend'
   $env:ZOOFFER_DEMO_PASSWORD = '<your-local-dev-password>'
   .venv\Scripts\python scripts\seed_dev.py
   ```
   Accounts include `anna@example.com`, `mikhail@example.com`, and others.

5. Start the API:
   ```powershell
   $env:PYTHONPATH='backend'
   .venv\Scripts\python -m uvicorn zooffer.main:app --host 127.0.0.1 --port 8000
   ```

6. Start the website:
   ```powershell
   cd web
   npm install
   npm run dev
   ```
   Open <http://localhost:3000>. The Mini App is at `/tg`.

7. Bot (optional; requires `TELEGRAM_BOT_TOKEN`):
   ```powershell
   $env:PYTHONPATH='backend;bot'
   $env:BOT_MODE='polling'
   .venv\Scripts\python -m zooffer_bot
   ```

## Production deployment (overview)

The production topology is split across two machines and is already defined by the Compose files
(requires a domain, VPS, and tunnel to the home machine holding the data — blockers B7/B2):

1. Use `infra/prod.env.example` and `infra/vps.env.example` to create environment files
   with real secrets (the repository contains templates only; `CHANGE_ME_*` values are rejected in production).
2. On the data machine: `docker compose -f infra/compose.prod.pc.yaml up -d`
   (PostgreSQL, Redis, backend, bot).
3. On the VPS: `docker compose -f infra/compose.prod.vps.yaml up -d --build`
   (web + Caddy with TLS; API/media/bot are accessible through tunnel-upstream).
4. Apply migrations (`alembic upgrade head`) and create the first administrator
   (`scripts/bootstrap_admin.py`, using a one-time token from the environment).

See [docs/DEPLOY.md](docs/DEPLOY.md) and [docs/RUNBOOK.md](docs/RUNBOOK.md) for details, verification, and rollback.

## Implementation status

| Area | Status | Verification |
|---|---|---|
| Domain model, API, privacy | ✅ Verified | 74 pytest tests, including privacy canaries and IDOR |
| Website, account area, admin UI | ✅ Verified | typecheck, lint, production build, QA at 390/1280 px |
| Mini App screens | ⚠️ Implemented, not live-verified | `/tg/*` renders locally; bot token required |
| Bot logic and notifications | ⚠️ Implemented, not live-verified | `test_bot.py` with fakes; B2 required |
| Demo billing (fake provider) | ✅ Verified | `test_payments.py`; checkout → activation → refund |
| YooKassa | ⚠️ Code exists | no sandbox credentials (B4) |
| Telegram Stars | 🔒 Blocked | no bot/merchant (B5) |
| Email | 🔒 Blocked | no SMTP (B6); local console adapter |
| Production hosting and media storage | 🔒 Blocked | no host/domain (B7) or object storage (B9) |
| E2E and load tests | ⏳ Not started | manual QA; no quota load test |

See [docs/REQUIREMENTS_TRACEABILITY.md](docs/REQUIREMENTS_TRACEABILITY.md) for the current table.

## Security and privacy

- Sessions in HttpOnly cookies, HMAC-SHA256 tokens, rotation on privilege changes, and per-device revocation.
- Double-submit CSRF and Origin checks; IDOR protection on every private resource.
- Private data in a separate encrypted table with a blind index; allowlisted public DTOs; leakage canary tests.
- Upload validation, re-encoding, and server-generated file names.
- Staff RBAC and mandatory MFA sessions; audit log of administrator actions.
- Payment webhooks are verified, protected from replay, and checked against amounts.

See [docs/PRIVACY_MODEL.md](docs/PRIVACY_MODEL.md) · [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md) · [docs/SECURITY_REPORT.md](docs/SECURITY_REPORT.md).

## Payments

Demo checkout works only when `PAYMENT_PROVIDER=fake` and the environment is `dev`/`test`; the interface labels it as a simulation and no money is transferred. The bot and Mini App do not offer card payments — Telegram Stars is not connected. See [docs/PAYMENTS.md](docs/PAYMENTS.md).

## Documentation

Start with [docs/README.md](docs/README.md). Key documents:
- [Architecture](docs/ARCHITECTURE.md) · [ADRs and decisions](docs/DECISIONS.md)
- [Privacy model](docs/PRIVACY_MODEL.md) · [Threat model](docs/THREAT_MODEL.md)
- [Payments](docs/PAYMENTS.md) · [Telegram integration](docs/TELEGRAM.md)
- [Security report](docs/SECURITY_REPORT.md) · [Test report](docs/TEST_REPORT.md)
- [Runbook](docs/RUNBOOK.md) · [Blockers](docs/BLOCKERS.md) · [Known issues](docs/KNOWN_ISSUES.md)
- [Contributing](CONTRIBUTING.md) · [Security policy](SECURITY.md) · [Changelog](CHANGELOG.md)

## Roadmap

The next steps are blocked by external dependencies rather than code
(see the full table in [docs/BLOCKERS.md](docs/BLOCKERS.md) and details in [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md)):

- Live Telegram: bot token, HTTPS webhook, Mini App `/setdomain`,
  first Telegram Stars purchase/refund (B2, B3, B5), and a live cryptocurrency payment (B10).
- Payments: YooKassa sandbox run and fiscalization (B4); chargebacks are not yet implemented (K15).
- Hosting and media: domain/VPS/tunnel (B7), S3-compatible storage with signed URLs (B9, K18).
- Legal: operator details (B8) and qualified legal review of documents (K14).
- Reliability and testing: durable bot update queue instead of in-process (K11),
  Playwright E2E and quota load tests (K5, K13), ZAP/container scan (K12).

## License

Proprietary project, all rights reserved — see [LICENSE](LICENSE). The legal templates in [docs/legal](docs/legal) require review by a qualified Russian lawyer. Operator details are placeholders until the owner supplies real information (B8).
