<p align="center">
  <img src="docs/assets/banner.svg" width="100%" alt="Zooffer — good to have your people nearby">
</p>

<p align="center">
  <a href="https://github.com/l0s33r/Zooffer/actions/workflows/ci.yml"><img src="https://github.com/l0s33r/Zooffer/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-proprietary-244c3c" alt="Proprietary license"></a>
  <a href="README.ru.md">Русский</a>
</p>

# Zooffer

**Good to have your people nearby.**

A Russian-language neighbourhood for people who love animals. Meet other owners, explore useful places and services, share stories, help lost pets and find homes for animals. The website, Telegram Mini App and bot use one FastAPI service and one account.

![Zooffer landing page — local fixture](docs/assets/home.webp)

> Launch candidate, not a live marketplace. Screenshots are from the built application against synthetic local data. No real pets, payment records or user profiles appear in them.

## What's inside

| Everyday life | Finding a home |
| --- | --- |
| Community directories: stories, questions, lost animals, events, places and services | Animal profiles, moderated listings, location and breed filters, discovery cards |
| Shelter and organisation pages, partner catalogues and shop/product browsing | Mutual-interest matches, explicit inquiries, private chat, saved listings |
| Moderated content submission and reporting | Publication consent, re-review, blocking, account data export and deletion |

The pilot protects free access to core community and adoption features. Animal commercial listings and market orders are deliberately **disabled by default** pending operator approval and legal review. Live walks/map position sharing and a full social feed are not part of this release.

| Community | Search |
| --- | --- |
| ![Community screen](docs/assets/pilot-ui/community-desktop.webp) | ![Search with synthetic listing](docs/assets/search.webp) |
| Listing | Telegram Mini App |
| ![Listing details](docs/assets/listing.webp) | ![Telegram Mini App](docs/assets/miniapp.webp) |

## Payments and operations

- Telegram Stars adapter: server-approved integer XTR prices, payer binding, signed webhook, idempotent fulfillment, uncertain refund reconciliation and staff review. Manual renewal; no claim of automatic recurring billing.
- Local fake checkout for development/test only; no live payment or Telegram delivery in CI.
- Staff RBAC, step-up TOTP, verified-session checks, rate limits, exact permissions, moderated publication, private media access and protected PostgreSQL/Redis.
- Single-host Docker Compose deployment with non-root services, TLS via Caddy, migrations, readiness probes, backup and restore runbook.

| Admin payments | Mobile community |
| --- | --- |
| ![Synthetic admin payment records](docs/assets/admin-payments.webp) | ![Mobile dark directory](docs/assets/pilot-ui/services-dark-390.webp) |

## Architecture

```mermaid
flowchart LR
  W[Next.js website] --> A[FastAPI services]
  M[Telegram Mini App] --> A
  B[aiogram bot] --> A
  A --> P[(PostgreSQL 16)]
  A --> R[(Redis 7)]
  A --> F[Protected media]
  B -. verified webhook .-> T[Telegram Bot API]
```

| Layer | Stack |
| --- | --- |
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic |
| Database / cache | PostgreSQL, Redis |
| Web / Mini App | Next.js 16 App Router, React, TypeScript |
| Bot | aiogram 3 |
| Tests / delivery | pytest, HTTPX, real PostgreSQL, Chromium fixture journeys, Docker Compose, GitHub Actions |

## Run locally

Start PostgreSQL and Redis: `docker compose -f compose.dev.yaml up -d`. Copy `.env.example` to `.env` and set independent local secrets privately. See [local setup and operations](docs/RUNBOOK.md), [QA instructions](docs/WEB_UI_QA.md), and [browser test commands](web/tests/README.md).

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e "backend[dev]"
export PYTHONPATH=backend
alembic -c backend/alembic.ini upgrade head
uvicorn zooffer.main:app --host 127.0.0.1 --port 8000
```

In a second terminal:

```bash
cd web
npm ci --legacy-peer-deps
npm run dev
```

Website: http://localhost:3000 · Mini App: http://localhost:3000/tg.
For Windows, activate the virtual environment with `.venv\Scripts\Activate.ps1` and set environment variables with PowerShell `$env:PYTHONPATH='backend'`. Demo seeding is optional and development-only; never seed fictitious listings in production.

## Deploy and verify

1. Read [deployment](docs/DEPLOY.md) and [launch readiness](docs/LAUNCH_READINESS.md).
2. Configure DNS, TLS, independent secrets, owner Telegram credentials, storage and email.
3. Stage the single-host Compose stack; verify migrations, database readiness, backup and restore.
4. Approve real prices, legal documents, support and moderation capacity; perform a controlled Stars purchase/refund before enabling paid features.
5. Keep pilot commerce disabled until the documented gates are met.

The verified product flows include real PostgreSQL transactions, concurrency and authorization tests, browser journeys with fixtures, and non-root container readiness/restore. See [CI checks](https://github.com/l0s33r/Zooffer/actions/workflows/ci.yml) and [QA evidence](docs/WEB_UI_QA.md). Provider credentials and real device/host acceptance remain owner-dependent. A reviewed upstream Python image-processing advisory remains tracked; the project does not claim zero security risk.

## Further reading

[Architecture](docs/ARCHITECTURE.md) · [Threat model](docs/THREAT_MODEL.md) · [Privacy](docs/PRIVACY_MODEL.md) · [Payments](docs/PAYMENTS.md) · [Telegram](docs/TELEGRAM.md) · [Runbook](docs/RUNBOOK.md) · [Security policy](SECURITY.md) · [Changelog](CHANGELOG.md)

Brand assets: [light](docs/assets/logo.svg) · [dark](docs/assets/logo-dark.svg) · [app icon](docs/assets/logo-icon.svg) · [Telegram avatar](docs/assets/telegram-avatar.png).

Proprietary software. See [LICENSE](LICENSE).
