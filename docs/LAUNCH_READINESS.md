# Commercial pilot readiness

This is a self-deployable release candidate, not evidence of a live service or revenue.
The checklist below is deliberately fail-closed. test-mode orders, synthetic Bot API updates
and local PostgreSQL tests are not real purchases.

## Product scope

- Free reviewed adoption/rehoming, pet discovery, messaging, lost-pet reporting.
- Community stories, events, channels and Q&A are reviewed before public visibility;
  subsequent edits revoke approval until reviewed again. Rejected items remain private.
- Public photos require an active owner and visible, unexpired listing. Draft images
  are visible only to their owner and MFA-authorised staff. New responses are no-store.
- Exact lost-pet sightings are visible to the report owner only; public coordinates
  are rounded and radius search uses rounded pins. Do not post home addresses.
- The operator sees review and report queues. User reports require a real human decision.
- Production animal sale/mating/breeding and physical retail order creation are disabled
  by default. These features remain in code and test/demo but require explicit legal,
  animal welfare, seller verification, fulfillment and moderation approval to enable.
- New video upload is disabled in production until a controlled media pipeline and rights
  verification exist. Veterinary endorsement is disabled until real credential verification.
- The service does not hold animal sale funds, promise vet care, or guarantee matches.
- No fabricated users, reviews, partner endorsements or production seeding.
- Consent is versioned; the adult declaration is self-attestation, not age verification.

## Required owner decisions

| Gate | Default | Before enabling |
|---|---|---|
| Telegram bot and Login/Mini App | Owner must configure | Real bot token, domain, BotFather settings and verified callback delivery |
| Digital subscriptions | Disabled | Owner approves actual Stars prices, refund/support terms and staging purchase + refund |
| Animal sale, breeding, mating | Disabled | Qualified legal/veterinary review, seller verification/appeal and staffing |
| Retail orders | Disabled | Merchant, inventory, terms, delivery, returns, taxes and fraud/legal review |
| Legal pages | Placeholders | Real operator/contact, jurisdiction-specific advice, privacy/retention and incident workflow |
| Public launch | Not performed | Hosting, TLS, backups, monitored support, active moderators and all smoke checks |

Do not enable a gate merely to remove a warning. A successful build is not a legal opinion.
No Telegram token, domain, real transaction or real hosting resource is supplied by this repository.

## Payment controls

Official Telegram digital goods guidance: https://core.telegram.org/bots/payments-stars
and Bot API: https://core.telegram.org/bots/api#payments.

All bot/Mini App digital purchases are exclusively Stars (XTR). No external crypto wallet or
card route in Telegram. New production orders require a single linked Telegram identity,
approved server-side price, explicit enabled gate and active account. The order snapshots
payer/amount/currency/term; precheckout reserves the order and validates payer and amount.
A duplicate query ID is tolerated, another checkout for the same order is rejected. Only
authenticated Telegram successful-payment receipts grant access. Charge IDs are unique; repeated
delivery and concurrent processing do not extend the period twice. A receipt that cannot settle
is durably recorded for operator review rather than discarded.

No silent recurring charges: users manually renew the same plan. A different plan is available
after expiry; no double-counted upgrade credit. Refund requests are durable before the external
call, retries of uncertain outcomes are blocked, verified refund receipts reconcile independently.
The same-plan Stars ledger preserves remaining periods from other paid orders; legacy cases
without duration snapshots require review. Separate XTR and RUB totals in reconciliation.

The operator must check pending refunds and rejected receipts on each reconciliation run.
The MFA-protected Stars review queue exposes the exact charge/amount without raw payer identity.
Superadmin-only unmatched refund creates a durable pending request; a charged receipt that
is already accounted for by a normal order can instead be marked resolved without moving funds.
An uncertain provider result stays pending until authoritative Telegram refund receipt or owner
reconciliation. The pending review and ordinary refund screens can perform a bounded read-only
official getStarTransactions check for the exact outgoing original charge/user/amount; absence
does not prove failure and cannot trigger a repeat refund. Never retry the charge or refund
solely because the HTTP response was lost.
Legacy non-Stars paid time must end before Stars renewal, so provider transition cannot erase
remaining entitlements.

## Security evidence and limits

- Local PostgreSQL 16 with UTF-8 locale, Alembic migrations and regression tests exercise identity,
  webhook retry/deduplication, concurrent checkout/stock, moderation, report visibility, and media.
- CI has separate non-root container/migration/seed/health and PostgreSQL backup/restore drill.
  Actual CI results are linked on GitHub; deployment still requires real-owner staging verification.
- The raw dependency advisory artifact is retained. Pillow 13.0.0 currently reports
  GHSA-rr9w-vmjp-9cg9 / CVE-2026-137940 (no fix listed). The vulnerable ImageMath integer
  operation is not used in application source; TIFF is excluded before decoder invocation,
  input bytes/pixels and parallel image processing are limited. A regression test checks reachability.
  This does **not** mean Pillow is free of vulnerabilities. The narrow CI review expires
  2027-01-28 or earlier when a patched release appears; unknown advisories block CI.
- Production auth/rate limiting fails closed if this critical Redis dependency is unavailable;
  readiness includes PostgreSQL and Redis. TLS and reverse-proxy trust are explicit.
- Previously public immutable caches cannot be retroactively recalled; purge old CDN caches
  if deploying over an earlier environment. New media is no-store to permit revocation.
- Independent legal review, live provider/staging verification, production load testing,
  off-site restore drill and incident monitoring remain mandatory before public launch.
