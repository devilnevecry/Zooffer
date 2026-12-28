# Full Zooffer Project Audit

> The audit was conducted as of 24.11.2026. The project was located at `C:\Users\nu11\Documents\GitHub\Zooffer`, with a live instance running at `http://localhost:3000/`. The source code was available locally (monorepo), but the working directory did not contain a Git repository (`.git` was not found). The remote repository is `https://github.com/l0s33r/Zooffer`. The audit covers the backend, bot, and web code, documentation, CI/CD, security, privacy, payments, Telegram integrations, and the live website.

## 0. Executive summary

**Zooffer** is a Russian-language platform for finding animals, posting listings (sales, mating, breeding, and rehoming), mutual matching, and private messaging. A single FastAPI backend serves the Next.js website, Telegram bot (aiogram 3), and Telegram Mini App (`/tg`). Its key feature is privacy by design: other users see only a public first name, an optional surname, or the localized label for "Owner", never contact details, internal IDs, Telegram IDs or usernames, photos, or online status. The domain model, API, privacy controls, and website have been verified (74 pytest tests, typecheck, lint, production build, 56 routes). Live external integrations (Telegram, real payments, SMTP, production hosting, and S3) are blocked by a lack of credentials or infrastructure. The project is proprietary.

## 1. General information

- **Name**: Zooffer ("care in every encounter")
- **Repository**: `https://github.com/l0s33r/Zooffer`
- **Local path**: `C:\Users\nu11\Documents\GitHub\Zooffer`
- **Live website**: `http://localhost:3000/` (dev)
- **API**: `http://localhost:8000` (FastAPI)
- **Mini App**: `/tg`
- **Telegram bot**: `@zooffer_bot` (default; configurable)
- **Telegram channel**: `@zooffer`
- **License**: proprietary (all rights reserved), see `LICENSE`
- **Web version**: 0.1.0 (`web/package.json`)
- **Authors**: `CODEOWNERS` (verify), contributors through PRs

## 2. Monorepo structure

```
Zooffer/
├── backend/        FastAPI app, SQLAlchemy models, Alembic migrations, tests
├── bot/            aiogram 3 bot, signed callbacks, notification worker
├── web/            Next.js App Router (website + /tg Mini App)
├── docs/           architecture, ADRs, privacy, payments, runbook, reports
├── infra/          production compose, Caddyfile, env examples, init postgres
├── scripts/        seed_dev/prod, bootstrap_admin, ci.ps1
├── legacy/         reference material (gitignored, not imported)
├── .github/        workflows (ci.yml, release.yml), issue/PR templates, dependabot
├── compose.dev.yaml
├── Dockerfile
├── .env.example
├── README.md / README.ru.md
├── CONTRIBUTING.md / SECURITY.md / CHANGELOG.md / LICENSE
```

## 3. Technology stack

| Layer | Technologies |
|---|---|
| Backend | Python 3.12, FastAPI 0.115→0.162, SQLAlchemy 2 (async), Alembic, PostgreSQL 16 |
| Cache/rate limits/queue | Redis 7 (with a local fallback for a single development process) |
| Website and Mini App | Next.js 16 App Router, React 19, TypeScript, global CSS |
| Bot | aiogram 3, signed callbacks, webhook or long-polling |
| Tests | pytest + httpx ASGI, separate PostgreSQL test database |
| CI | GitHub Actions: ruff, mypy, pytest, tsc, ESLint, build, bandit, gitleaks |
| Fonts | @fontsource/onest, @fontsource/unbounded |
| Media | Pillow (re-encode WebP, strip EXIF/GPS), local disk (dev) |
| Password security | Argon2id |
| Encryption | cryptography (encrypted private-data table, HMAC blind index) |
| Observability | structured JSON logs (request/correlation IDs), Prometheus metrics, `/healthz`, `/readyz` |
| Proxy (prod) | Caddy (TLS, HSTS, CSP, request limits) — not configured |
| Containers | non-root, read-only filesystem where possible |

## 4. Architecture

- **Modular monolith**: one FastAPI backend, shared domain/service layer. The bot imports the same services rather than duplicating rules. The website and Mini App call the HTTP API.
- **All authoritative state lives in PostgreSQL**; clients hold no critical state. There is no SQLite fallback.
- **Backend layers**: API (Pydantic v2 validation, permissions, explicit response schemas; ORM objects are not serialized) → Services (transactions, invariants) → Repositories/queries (data access). Public read paths project into DTOs from allowlisted columns and never join `user_private_data`.
- **Identity**: one `users` row is canonical. `auth_identities` maps providers (`password`, `telegram`) to the user; Telegram uses a numeric user ID, never the username. Sessions use random 256-bit tokens in HttpOnly cookies; only the HMAC-SHA256 hash is stored. Idle/absolute expiry, rotation on login and privilege changes, and per-device revocation. CSRF uses SameSite=Lax + double-submit token + Origin validation.
- **Privacy**: private fields exist only in `user_private_data`/`credentials`/`auth_identities`/`payment_*`/`documents`. Each public response uses an explicit Pydantic model with allowlisted fields and a contract test. Public identifiers use opaque UUIDs and transliterated slugs. The canary suite plants unique sentinels in private fields and scans API responses, HTML, RSC payloads, metadata, sitemap, bot messages, and notifications. `owner_display_name` is the only owner identity field in public DTOs (first name + optional surname, or `null` → the localized "Owner" label).
- **Quotas and matching**: `daily_quota_usage` keyed by `(user_id, quota_date)` (local Europe/Moscow date). A swipe takes place in one transaction: `INSERT ... ON CONFLICT DO UPDATE ... WHERE used_count < limit RETURNING used_count` + unique `(user_id, target_type, target_id)` swipe constraint + idempotency key. Matching runs in the same transaction, with a canonical ordered pair of animals and a unique index, so concurrent likes create neither duplicates nor omissions. Undo requires an entitlement and restores one quota unit.
- **Media**: `MediaStorage` protocol with a local adapter (dev/test). Uploads are checked by content, size/pixel limits, Pillow re-encoding (strip EXIF/GPS, remove embedded payload), and storage under server-generated keys. S3 adapter and signed URLs for private documents are **not implemented** (blocker B9).
- **Observability**: structured JSON logs with request/correlation IDs and PII minimization, Prometheus metrics on a protected endpoint, `/healthz`, `/readyz`. Production uses Caddy (TLS, HSTS, CSP, limits) — not configured (B7). Containers run as non-root with a read-only filesystem where possible.

## 5. Functional modules

### 5.1. Discovery and matching
- Five listing purposes (sale, mating, breeding, rehoming, +?), full-text search, filters, and keyset pagination.
- Swipe feed and shared daily quota across website/bot/Mini App (20 by default).
- A match is created only after mutual likes within one transaction.
- Favorites (idempotent add/remove, owner-scoped), undo (requires entitlement).

### 5.2. Listings and animal profiles
- Listing creation wizard with resume support (draft → publish).
- Animal profiles (animal-manager).
- Photo pipeline: content validation, size limits, EXIF removal.
- Moderation queue and report handling.
- Publication requires at least one photo; contact details result in `pending_moderation`.

### 5.3. Private messaging
- Conversations open only on explicit request, not on a like.
- Blocking, reporting, notification preferences, and quiet hours.
- Conversation membership, ordering, pagination, and unique message reports.

### 5.4. Accounts and privacy
- Password and Telegram sign-in (Login Widget, Mini App initData).
- Email verification and reset (hashed tokens, enumeration-resistant responses, session revocation).
- Sessions with HMAC-hashed tokens and CSRF protection.
- Staff MFA (TOTP).
- Account deletion and data export (`GET /api/v1/account/export`, `DELETE /api/v1/account`).
- Privacy settings and notification preferences.

### 5.5. Administration
- Moderation, reports, users, support tickets, audit log.
- Settings, payment orders, refunds, and permission management.
- Every endpoint requires RBAC and a verified MFA session.
- Manual entitlement grants (audited), payment reconciliation.

### 5.6. Billing (payments)
- `PaymentProvider` interface with a deterministic fake provider (dev/test).
- Providers: fake (dev/test), YooKassa (adapter, blocked B4), Telegram Stars (blocked B5), Robokassa (adapter), crypto wallet (additional path, B10).
- Server-controlled prices (kopecks), signed webhooks, and idempotent event processing.
- Subscription cancellation with access until the end of the period.
- Upgrade/downgrade with unused time prorated.
- No silent auto-renewal — a new payment is required for each period.
- Demo flow: create order → checkout → demo-confirm → activation; replay is idempotent.
- Plans with `is_placeholder_price`; production rejects placeholder prices.

### 5.7. Telegram integration
- Bot (aiogram 3) + Mini App (`/tg` routes).
- Signed callbacks, webhook or long-polling.
- Notification worker (in-process, non-durable).
- Onboarding, deep links, webhook validation.
- Mini App: discovery, listings, listing, favorites, matches, chats, chat, profile, partners, search, support, subscription.
- Telegram Stars: invoice flow, pre-checkout validation, idempotent activation, refund (blocked B5).
- Telegram Login Widget on the website.

### 5.8. Media and uploads
- Content sniffing, size/pixel limits, WebP re-encoding, EXIF/GPS stripping.
- SVG/text/empty/oversized uploads are rejected.
- Private documents are not routed through `/media`; path traversal is blocked.
- Local disk only (B9).

### 5.9. Administration, moderation, and reports
- Reports for listing/animal/message/user; membership and uniqueness rules.
- Rate limits for messages, reports, and support tickets.
- Administrator action audit log.

### 5.10. Notifications
- In-app filtering according to preferences; quiet hours.
- Push notifications through Telegram (bot).
- Moderation and support notifications.

## 6. API routes

The full list of endpoints is in `docs/PAYMENTS.md` and `backend/zooffer/api/v1/`. Main groups:
- `/api/v1/auth` — register/login/logout/telegram/email-verify/reset/consent
- `/api/v1/account` — me, settings, animals, listings, favorites, matches, chats, notifications, export, delete
- `/api/v1/listings`, `/api/v1/animals` — listing and animal CRUD
- `/api/v1/discovery` — feed, swipe, undo, favorites
- `/api/v1/messaging` — conversations, messages, blocks, reports
- `/api/v1/media` — upload, serve
- `/api/v1/reports` — user reports
- `/api/v1/notifications` — prefs, list
- `/api/v1/billing` — plans, subscription, orders, demo-confirm, webhooks, cancel
- `/api/v1/admin/*` — moderation, users, reports, support, settings, payments, audit, entitlements
- `/api/v1/public/plans`
- System: `/healthz`, `/readyz`, `/metrics` (protected), `/api/docs`

## 7. Database models

Models in `backend/zooffer/db/models/`: user, animal, listing, discovery, messaging, billing, quota, partner, geo, system. Key tables: `users`, `auth_identities`, `user_private_data`, `credentials`, `animals`, `listings`, `listing_photos`, `swipes`, `daily_quota_usage`, `matches`, `conversations`, `messages`, `notifications`, `plans`, `subscriptions`, `orders`, `payment_events`, `reports`, `audit_log`, `support_tickets`, `partner_offers`, `consents`, `geo`.

## 8. Web application (Next.js)

- **Routes (56)**: home, discovery, search, catalog/[purpose], listing/[slug], account/* (animals, listings, favorites, matches, chats, notifications, settings, subscription, checkout), admin/* (moderation, users, reports, support, settings, payments, audit), legal/*, login, register, forgot/reset-password, verify-email, partners, support, tg/* (Mini App).
- **Components**: ~70 (site-header/footer, tab-bar, auth, listing-card/wizard/manager/gallery, discovery-deck, chat-panel, checkout, notification-center, settings-panel, search-*, admin/*, miniapp/*, etc.).
- **Output**: standalone (Docker).
- **Rewrites**: `/api/:path*` and `/media/:path*` → backend.
- **Fonts**: Onest, Unbounded (fontsource).
- **SEO**: sitemap.ts, robots.ts, opengraph-image.tsx.

## 9. Bot (aiogram 3)

- Structure: `bot/zooffer_bot/`, with handlers (start, menu, discovery, listings, favorites, chats, payments, support, widgets, fallback, common), keyboards, states (FSM), services, middlewares, notifications, polling, webhook, dispatcher, config, texts, callbacks.
- Modes: polling (dev) / webhook (prod).
- Throttling: per-user 25/10s, global 200/10s.
- FSM TTL 3600s.
- Notification worker: batch 20, interval 15s, max age 24h.
- Excluded from mypy (aiogram union narrowing).

## 10. CI/CD

- **GitHub Actions**: `.github/workflows/ci.yml`, `release.yml`.
- **Local gate**: `scripts/ci.ps1` (PowerShell).
- **Checks**: ruff lint+format, mypy (71 files), bandit (SAST), pytest (74, PostgreSQL), tsc, eslint, prettier, next build (56 routes), pip-audit, npm audit, gitleaks (Docker).
- **Dependabot**: `.github/dependabot.yml`.
- **Templates**: issue (bug/feature/security), PR template, CODEOWNERS.
- **B1**: remote presentation/PRs/releases/milestones were not configured (no gh CLI/token); local CI passes, remote received main+tags 2026-10-25.

## 11. Security report

- **Automated tests**: 74 pytest passed; ruff, mypy, bandit, eslint, tsc, prettier, build — PASS; pip-audit/npm audit — 0 vulnerabilities; gitleaks — no leaks.
- **Controls**: Argon2id, HttpOnly cookie sessions, HMAC-hashed tokens, idle/absolute expiry, rotation, CSRF double-submit + Origin, TOTP MFA for staff (requires `user.mfa_enabled` AND `session.mfa_verified_at`), Telegram Login/initData replay protection, single-use link tokens.
- **Authorization**: ownership filtering, foreign → 404, RBAC via `permission_required(...)`.
- **Input/uploads**: Pydantic `extra="forbid"`, content-sniff, pixel/size limits, re-encode WebP, EXIF strip, SVG/text/empty/oversized rejected, private documents not routed through `/media`, path traversal blocked.
- **Privacy**: separate encrypted table + HMAC blind index, public DTO allowlists, canary suite.
- **Quotas**: atomic PostgreSQL update, swipe idempotency, unique match constraint.
- **Messaging/abuse**: conversation membership, blocks, rate limits, unique reports.
- **Payments**: server-controlled prices, HMAC-signed fake webhooks, deduplication by `(provider, provider_event_id)`, amount/currency checks, ownership, YooKassa re-fetch, refund/revoke, admin audit.
- **Residual risks**: live Telegram/payment unverified (R1), unsigned YooKassa notifications + IP allowlist (R2), no load/concurrency/ZAP/container scan (R3/R4), in-process non-durable bot queue (R5), legal templates (R6), aiogram typing not enforced by mypy (R9).
- **Hardening checklist**: strong secrets, COOKIE_SECURE, HTTPS/HSTS/CSP, IP allowlist, secret rotation, container scanning, alerting, ZAP baseline, legal review.

## 12. Privacy model

- Allowlisted public DTOs; `owner_display_name` is first name + optional surname or the localized "Owner" label.
- Private data in a separate encrypted table with a blind index.
- Canary suite: private-field sentinels, scanning API/HTML/RSC/sitemap/bot/notifications.
- Opaque UUIDs + transliterated slugs in URLs.
- Account export and deletion; consent is versioned.
- Geolocation: city/district only (~1 km cell), no exact coordinates in discovery.
- Media: EXIF/GPS stripping, server-generated keys.

## 13. Blockers (B1–B10)

| # | Item | Status | Missing requirements |
|---|---|---|---|
| B1 | GitHub remote presentation/PRs/releases/milestones/CI | IMPLEMENTED-UNVERIFIED | gh CLI/token |
| B2 | Live Telegram bot | READY-FOR-CONFIG | real token |
| B3 | Telegram Login/Mini App live auth | READY-FOR-CONFIG | token, short name, /setdomain |
| B4 | YooKassa production | OPTIONAL/BLOCKED | shop id, secret key, merchant, fiscalisation |
| B5 | Telegram Stars live | IMPLEMENTED-UNVERIFIED | token + first purchase/refund |
| B6 | Transactional email | NOT USED at launch | SMTP; email-auth disabled in prod |
| B7 | Production hosting/domain/TLS/Caddy | IMPLEMENTED-UNVERIFIED | VPS, domain, DNS, tunnel, TLS |
| B8 | Operator details | PLACEHOLDERS READY | full name, taxpayer ID (INN), address, email (owner) |
| B9 | S3-compatible object storage | BLOCKED | bucket, creds, public origin/CDN |
| B10 | Crypto wallet (Walt) live | IMPLEMENTED-UNVERIFIED | wallet address/asset, first transfer |

## 14. Known issues (K1–K18)

Key issues: K8 (High, bot/Mini App live unverified), K9 (High, YooKassa sandbox), K10 (Medium, Stars not implemented — bot/Mini App do not offer cards), K14 (High, legal docs review), K18 (Medium, local storage only), K3 (Medium, branch protection), K5 (Medium, no concurrency stress), K11 (Medium, non-durable bot queue), K12 (Medium, no ZAP/container scan), K13 (Medium, no Playwright E2E). The remaining issues are Low (tooling, docs, typing).

## 15. Compliance (Russia)

- Federal Law No. 152-FZ: lawful purpose/minimal data, separate private data (encrypted + blind index), data localization (Russia-located PG — blocked B7), subject access/export, deletion, consent withdrawal, retention schedule (REVIEW), processor agreements (blocked), cross-border transfer (Telegram — REVIEW), security measures (implemented), breach notification (draft).
- Advertising: erid/ad_label fields implemented; reporting process blocked (B8).
- Payments: price/terms before payment, no auto-charge (every period requires a new payment), receipts/Federal Law No. 54-FZ (blocked B4), refund path, consistent pricing (REVIEW), card data never stored, minors policy (REVIEW).
- Content/animal welfare: prohibited content checks, purpose-aware price labels ("To a good home", "Rehoming"), welfare policy needs review.
- Telegram: foreign service, legal basis for processing Telegram identifiers — REVIEW.

## 16. Testing

- **74 pytest tests** (auth, listings, discovery, messaging, privacy, admin, reports, payments, bot logic) — all PASS.
- Coverage: health/readiness, register/login/logout, Telegram auth, email verify/reset, encryption at rest, listing lifecycle, publication rules, input allowlists, IDOR/BOLA, upload attacks, media path traversal, discovery feed, swipe idempotency, server-side quota, undo, mutual matching, skip semantics, favorites, messaging, notifications, privacy canaries, admin RBAC/MFA, reports, payments (bad sig, mismatch, duplicate, ownership, refund, grant, reconcile), bot logic (signed callbacks, onboarding, deep links, webhook validation, notification worker).
- **Gaps**: no concurrency stress, Playwright E2E, Mini App/bot transport tests against live Telegram API, quota load tests, or ZAP/container scan.
- **Manual QA**: docker compose ps healthy, alembic upgrade head, /healthz /readyz /api/docs, visual QA at 390/1280 px, fake checkout end-to-end, admin payments UI, MFA settings, Mini App subscription screen.

## 17. Documentation

Index: `docs/README.md`. Key documents:
- ARCHITECTURE.md, DECISIONS.md (ADR), PRIVACY_MODEL.md, THREAT_MODEL.md
- PAYMENTS.md, TELEGRAM.md, COMPLIANCE.md
- SECURITY_REPORT.md, TEST_REPORT.md, REQUIREMENTS_TRACEABILITY.md
- RUNBOOK.md, BLOCKERS.md, KNOWN_ISSUES.md, IMPLEMENTATION_PLAN.md
- legal/ (templates), adr/
- CONTRIBUTING.md, SECURITY.md, CHANGELOG.md, LICENSE

## 18. Live website (localhost:3000)

Verified pages: `/` (home), `/discovery` (discovery). The site renders correctly, showing an empty showcase (possibly no seed data in the production database), guest browsing with a quota. Navigation: Discovery, Search, Partners, Help. Footer: documents (privacy, terms, personal-data, requisites, rules, offer), links to the Telegram bot/channel. Pages: legal/*, account/*, admin/*, catalog/[purpose], search, support, partners, verify-email, forgot/reset-password, register, login.

## 19. Observations, risks, and comments

1. **Strong engineering culture**: privacy by design with canary tests, RBAC+MFA, atomic quotas, idempotent payments, versioned consent, security report, threat model, runbook, compliance checklist.
2. **All external integrations are blocked** (Telegram, YooKassa, Stars, SMTP, hosting, S3) — the project is local, not production-ready for media/payments/bot.
3. **Media uses local disk only** (B9) — does not scale, and signed URLs for private documents are missing.
4. **Legal templates** require legal review; operator details are placeholders (B8).
5. **No E2E/Playwright/load tests** — manual QA.
6. **In-process bot queue** is non-durable (K11) — risk of lost updates.
7. **Telegram is a foreign service** — legal analysis of Telegram identifier processing is needed (COMPLIANCE).
8. **No subscription auto-renewal** (by design) — a manual payment for each period.
9. **Crypto payments** (Walt) were added as an additional option — B10.
10. **Demo data** uses generated placeholder photos and is clearly marked.
11. **Privacy-first UX**: contacts/IDs/photos/online status are not exposed — a strong competitive advantage.
12. **Pricing consistency**: Stars pricing requires a documented conversion policy (REVIEW).

## 20. Items not verified

- Backend at runtime (whether the API is running on 8000 was not checked; only web on 3000).
- Real Telegram bot, payments, email, production hosting, S3.
- Playwright E2E, load/concurrency tests, ZAP baseline, container image scan.
- Account area/administration while authenticated (requires login).
- Runtime database schema (migrations were applied according to TEST_REPORT).

---

**Conclusion**: Zooffer is an engineering-mature project focused on privacy, security, and code quality (74 tests, strict gates, threat model, privacy canaries). Its modular monolith architecture uses FastAPI + Next.js 16 + aiogram 3, sharing a service layer. Core functionality has been implemented and verified locally; production readiness is blocked by external dependencies (Telegram, payments, hosting, S3, and legal details). A final production audit requires repository/CI access, configured integrations, legal review, and E2E/load tests.
