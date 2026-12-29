<p align="center"><img src="web/public/logo.svg" width="92" alt="Zooffer original logo"></p>

# Zooffer / v2

**У каждого свой хвост.**

[![CI](https://github.com/l0s33r/Zooffer/actions/workflows/ci.yml/badge.svg)](https://github.com/l0s33r/Zooffer/actions/workflows/ci.yml)
[Русский](README.ru.md) · [Deployment](docs/DEPLOY.md) · [QA](docs/QA.md) · [Launch checklist](docs/LAUNCH.md)

A completely new responsible pet matchmaking and neighbourhood platform. Built from a blank codebase rather than patched on top of the previous architecture. The prior tested version is preserved on [v1-archive](https://github.com/l0s33r/Zooffer/tree/v1-archive).

![New Zooffer homepage](docs/assets/home-1440.webp)

## Product

| Matchmaking | Community |
| --- | --- |
| Profile and private photo, compatibility filters, owner-declared welfare checklist, mutual interest, private chat, report and block. | Stories, posts, questions, reactions, bookmarks, comments, city/breed groups and group chat. |
| ![Desktop match view, synthetic data](docs/assets/discovery-1440.webp) | Lost-pet reports and private sightings, services, events, shelters, places, catalogues, coarse-area expiring walk meetups. |

| Mobile | Custom error screen |
| --- | --- |
| ![Mobile match view, synthetic data](docs/assets/discovery-390.webp) | ![Custom 404](docs/assets/404-390.webp) |

Screenshots use local synthetic test records. No claim of live users, successful breeding, full competitor parity or veterinary verification.

## Monetization and release gates

Optional 30-day Telegram Stars support tier: public support badge and expanded saved discovery presets (free 2, Plus 10); no auto-renewal. Price approved explicitly by the operator. Payment state is authoritative on the server, with validated payer and expected XTR, replay and refund reconciliation.

Production signup and matchmaking are opt-in until the operator has approved legal, welfare and moderation policies; email auth is development-only pending verified email recovery. Telegram is the production sign-in path. Animal transactions, real marketplace order payments and precise live tracking are **not enabled**. A free local community and optional digital benefits do not replace veterinary decisions.

## Architecture

- React, Vite and TypeScript, custom original marks/illustrations and responsive web & Telegram Mini App.
- FastAPI, SQLAlchemy 2, PostgreSQL, versioned empty-database bootstrap; test-only SQLite. No old schema reused.
- Telegram bot and signed authentication, shared API and Stars adapter.
- Caddy TLS/security headers, non-root application containers, isolated PostgreSQL, backup and disposable restore.
- Independent local QA on PostgreSQL: 32/32 tests, no skips; full build and responsive local fixture browser smoke. [Current QA evidence](docs/QA.md), [CI](https://github.com/l0s33r/Zooffer/actions/workflows/ci.yml).
- One tracked, time-limited upstream Pillow advisory; review required, no absolute security claim.

## Start locally

Install Python 3.12, Node 24 and PostgreSQL. Create an isolated dev database. Set a local DATABASE_URL and APP_ORIGIN; do not reuse live credentials. See [deployment documentation](docs/DEPLOY.md).

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
export APP_ENV=test
export DATABASE_URL='postgresql+psycopg://zooffer:dev-only@localhost:5432/zooffer_test'
export APP_ORIGIN=http://localhost:5173
python -m app.migrate
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second terminal, `cd web && npm ci && npm run dev`.

## Deploy

The recommended single-server installation is documented in [docs/DEPLOY.md](docs/DEPLOY.md). Do not copy sample secrets into production. Start with Stars disabled and no public users until the release checklist is satisfied.



## Documentation

[Product](docs/PRODUCT.md) · [Community API](docs/COMMUNITY.md) · [Billing and Telegram](docs/BILLING.md) · [Core architecture](backend/CORE.md) · [Security](docs/SECURITY.md) · [Acceptance](docs/ACCEPTANCE.md) · [Telegram launch draft](docs/TELEGRAM-LAUNCH.ru.md) · [Legal draft](docs/legal/TERMS-DRAFT.ru.md) · [Privacy draft](docs/legal/PRIVACY-DRAFT.ru.md).

[Original logo](web/public/logo.svg) · [Telegram avatar](docs/assets/telegram-avatar.png).


Proprietary software. [LICENSE](LICENSE).
