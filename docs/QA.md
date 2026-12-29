# QA evidence · Zooffer v2

## Current local results (29 December 2026)

Fresh isolated real PostgreSQL 17.12, bootstrapped from zero and exercised by the backend test suite and independent integration harness. The complete suite contains **32 passing tests, zero skips**, including the independent acceptance tests, PostgreSQL mutual-match concurrency, billing isolated PostgreSQL schemas and SQLite-specific community unit tests. No production records or real payment calls.

- Explicit consent, invalid auth, staff MFA step-up and replay, signing of synthetic Telegram data.
- Owner-only profile operations and media authorization; valid JPEG re-encoding and EXIF stripping.
- Conditional signup/matching/Stars availability; paused production gates prevent cross-owner pet and media access.
- Mutual-match idempotency and concurrency on actual PostgreSQL, blocking and message authorization.
- Moderation, city/breed groups, lost sightings, coarse coordinates, expiring meetups, private photo re-review, owner-only content controls.
- Export includes own core/community/billing records; deletion cascades personal content and media; minimum payment evidence retention is separately documented.
- Stars payer/currency/amount/payload validation in mocked transport, exact replay, early refund tombstone, uncertain refund no blind retries, optional saved-filter limit free 2 / Plus 10.

One Starlette TestClient deprecation warning; no failed tests. Production provider and device acceptance remain operator gates.

## Frontend

TypeScript check, ESLint, Prettier formatting and production Vite build successful. Backend uses Ruff formatting and static unused/undefined name checks. Browser smoke against a synthetic loopback API at 1440, 390 and 320 px, including registration/auth configuration, landing, custom 404, discovery and navigation. The screenshots are actual rendered views, with synthetic names and no fictitious launch population.

| Desktop | Mobile |
| --- | --- |
| ![Zooffer home](assets/home-1440.webp) | ![Zooffer mobile home](assets/home-390.webp) |
| ![Match view fixture](assets/discovery-1440.webp) | ![Match view mobile fixture](assets/discovery-390.webp) |
| ![404](assets/404-1440.webp) | ![404 mobile](assets/404-390.webp) |

## Actual integrated browser E2E

Independent real Chromium + production Vite build + Uvicorn + PostgreSQL 17.12, two synthetic user accounts, desktop 1440 and mobile 390. Created pet profiles with uploaded photos and verified images rendered, reciprocal swipe generated a match, both users read the same real stored chat message. Payment UI closed, nine mobile app/community routes and 404 had no horizontal overflow and no page errors. A 320px simulated Telegram SDK supplied correctly signed synthetic initData to actual backend and PG; consent and account creation passed. No app API mocked in this integrated run; only external Telegram assets/SDK replaced. Real Telegram clients and money remain unverified.

![Actual synthetic chat, real API](assets/chat-mobile-real.webp)

![Synthetic Telegram SDK, actual API](assets/telegram-synthetic-real-api.webp)

The reproducible test is `web/tests/browser_acceptance.py`. Run against disposable local PostgreSQL, Uvicorn on 8000 and Vite preview on 4173 (APP_ENV=test, APP_ORIGIN=http://127.0.0.1:4173, fixture Telegram secret matching the test, browser path and QA_ARTIFACTS set). Never run against production.

## Edge routing

The Caddy configuration was parsed and validated with v2.10.2, then a loopback-only HTTP copy was tested against the built site: landing 200, known app route 200 with noindex, unknown route 404 with original React error screen HTML, logo 200, domain-derived robots and sitemap. No DNS/TLS deployment or internet-facing listener.

## Security
One reviewed upstream Pillow advisory, no fix listed at the time of this check; see [security notes](SECURITY.md) and [core notes](../backend/CORE.md). This is not a claim of zero risk.

GitHub CI verifies PostgreSQL, independent acceptance, frontend build, browser fixture and nonroot container build/config/restoration. See the exact run for current status. Actual Telegram devices, TLS on the owned domain and a controlled real payment/refund must be checked by the operator after launch prerequisites are met.
