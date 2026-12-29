# Design record · 2026-12-29

Read [research](01-MARKET.ru.md), [journeys](02-PRODUCT.ru.md), [engineering](03-ENGINEERING.ru.md), [launch](04-LAUNCH.ru.md), [design boards](design/README.md) first. These records describe decisions and acceptance conditions. Check the release evidence for what actually passed.

## Evidence and open decisions

| Kind | Evidence or limit | Consequence |
|---|---|---|
| Verified in this workspace | The selected main tip was 69e5cbe. Seven Markdown files and no runnable code. No archive input. Docker ran PostgreSQL 17.12, Python 3.12.16, Node 24.24 and Caddy 2.11.9. The owner selected palette B. | Greenfield candidate. Compare an exact Git tree and workflow before promotion. |
| Protocol evidence | [Upstream Bot API Client.cpp](https://github.com/tdlib/telegram-bot-api/blob/5df614c91dab8662cfbb24a501ec89949fdcfebb/telegram-bot-api/Client.cpp) inspected for createInvoiceLink, answerPreCheckoutQuery, refunded_payment, getStarTransactions and refundStarPayment (user_id, telegram_payment_charge_id). The fetched master file had SHA256 e9f7549116ac31fdfe7a66d49265aa482133c24309aea9aa088c7aa820f27cd6. Independent signing library @tma.js/init-data-node 2.0.8 available. | Validate against external test vectors. No evidence of successful checkout. |
| Pending primary-source review | Cloud egress denied core.telegram.org. Recheck [Mini Apps](https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app), [Stars](https://core.telegram.org/bots/payments-stars), [API](https://core.telegram.org/bots/api), [terms](https://telegram.org/tos/bot-developers), [tile](https://operations.osmfoundation.org/policies/tiles/) and [geocoding](https://operations.osmfoundation.org/policies/nominatim/) terms on the planned launch date. | No public OSM endpoint default, assumed reward rate, or live bot activation. |
| Hypotheses | Market observations in 01, Saratov, initial breed coverage, pricing, retention, acquisition and conversion in 04. | No invented reviews, supply, interviews or claims of market share. Measure with consent before scaling. |
| Operator prerequisites | Jurisdiction and operator, age and verification standard, legal texts, data residency incl. mail, logs and backups, expert rules and expiration, incident and moderation staffing, domain and licensed maps, live Bot and terms, tax receipts and support coverage, budget and explicit permission for outreach/payment trials. | Local QA may use reserved addresses and test-only rules. A deployment flag cannot replace any of these decisions. Registration, breeding, billing and catalog are separate gates. |

## ADR 001 · single origin

FastAPI and Pydantic expose a versioned OpenAPI contract. React and TypeScript strict compile through Vite. FastAPI renders the small, curated public surface with Jinja autoescape. A private React shell boots only on authorized routes and uses the same origin. This replaces the proposed Next.js server. A second Node runtime would duplicate session checks, TLS routing and cache rules for four mostly static public templates. Revisit if public search pages or personalized SSR become a primary workload. No user HTML. A Caddy boundary terminates TLS on approved domains. One process can serve assets, SSR and APIs locally.

## ADR 002 · transactional model

Use PostgreSQL 17 and psycopg 3 with bound SQL and explicit constraints/locks in place of an ORM. The hard operations need row locks, conditional upserts, stable order, immutable history and SKIP LOCKED. SQL migrations run in order under a transaction lock with checksums. Apply forward fixes or restore a tested backup. Keep migrations independent of runtime metadata. PostgreSQL is also the source of durable internal notifications. Local polling avoids reconnect complexity and permits authorization on every read. Do not add Redis until measured contention warrants it.

Area is a typed district ID with an operator-defined centroid. The client need not send a GPS coordinate. No continuous location tracking, address search or reverse geocoding. PostGIS can be introduced for multi-city geoqueries once precision and retention have been assessed. A configured raster adapter is independent of list results. Prevent browser calls to a map vendor before consent.

For a small pilot store bounded, sanitized, encrypted binary assets alongside their ACL in PostgreSQL. This differs from S3. Atomic deletion, restore and access checks are simpler and no reusable bearer object links are needed. Track volume and backup duration. Migrate to an approved private object store before scaling, with a transactional tombstone, reconciler and the same online authorization. No document CDN. Do not use unverified public URLs as inputs.

## Data flow and trust boundaries

| Boundary | Data entering | Stored and returned | Principal risks and controls |
|---|---|---|---|
| Browser or Mini App → auth | email challenge or raw signed launch, age and consent | opaque cookie, digests for replay/session, private provider identity | spoof, replay and linking confusion. Verify ownership, short challenge TTL, explicit two-sided link, rotate session, Origin + CSRF, no identities in public DTOs |
| Owners → pet | breed, sex, birth, goals, district, photo | exact birth private, purpose-limited projections, no owner contact field | IDOR, over-sharing. Owner checks, review before discovery, edits revoke stale review and vote scope |
| Owners → media | bounded static image | encrypted sanitized object, purpose and state | parser bombs, malicious content and location leaks. Decode, re-encode, strip metadata, quarantine before access, human review where shared |
| Expert → rules, reviewer → proof | version, scope, expiry, evidence and reason | verified attributes only, private files under scoped checks | stale evidence or self-approval. Reject missing/expired/revoked/related cases, log staff reads and decisions |
| Neighbors → community | group, post, comment, event or lost notice | scoped published text, coarse area, private sightings | stalking, XSS and spam. No active HTML, rate limits, per-query membership, redaction, expiry, report and block |
| Participants → match | ordered pair, votes and messages | one active pair per purpose, message idempotency | unmatch, block and concurrent sends. Revalidate scope on every read/write under locks, hide both directions |
| Directory → request | moderated provider, requested time, decision | two parties, server state and constrained slot | impersonation and double booking. Service-specific ownership, atomic accept, no payment for goods |
| Bot → payment ledger | update, subject, charge, snapshot | minimized receipt, refund and time-limited entitlement | duplicate grant, charge mismatch, uncertain refund. Unique identifiers, immutable amounts, reconcile before retry |
| Staff → action | purpose, scope, step-up proof | actor, object, time, decision, no document or OTP in audit | privilege creep. Separate roles, no ambient bypass, step-up, review, independent backup |
| Operator → release | approved configuration and keys | secrets outside Git, redacted operational events | supply chain, egress and data loss. Locked dependencies, health, separate databases, encrypted recovery drills |

### Authorization matrix

| Principal | Allowed | Never implied |
|---|---|---|
| Guest | Public pages and specifically published, current coarse lost notice | Directory dump, inbox, pet records or downloads |
| Adult owner | Own records, matching by goal, group scopes, reports, requests, data rights | Another owner's evidence, sighting or private group thread |
| Provider / shelter | Owner with an approved listing, its own incoming requests | Review of own listing, access to other requests or payments |
| Moderator | MFA, pending publications, scoped reports, decisions with reasons | Payment or veterinary decision, all chats or arbitrary media |
| Evidence reviewer | MFA and submitted proofs for review | Approval of own pet, private vault, determining clinical health |
| Support | MFA and support queue, prepare refund for investigation | Final approval of own request, proof access |
| Administrator | MFA, operator-controlled roles, audited rule and refund administration | Generic access to all user files or free grants of paid status |

## API design

Use /api/v1 with typed bodies, generated client, UUIDs, UTC timestamps, ISO dates for birth, exact integer Stars. Public routes are separate. Owner properties are server-derived. Unauthorized object references are opaque 404s. Unauthenticated 401, policy 403, stale state 409, invalid input 422, throttling 429 with Retry-After. Return stable codes for UI translation, never validation values or traces. No unbounded feeds. Full data export requires recent authentication. Mutations must enforce idempotence by natural unique key or request token where replay has a material side effect. Version the contract in Git.

### Welfare state machine

Pair scope = unordered pet IDs + goal. Friendship and breeding are independent. Private → owner opt-in → human review → discoverable only under current policy → like/pass → mutual → scoped chat → closed. Block or withdrawal revokes permission immediately. An expired rule invalidates access without waiting for a cleanup job. Require the same allowed breed and species, opposite sex for breeding, intact attestation, independent explicit consent for each pet, an applicable expert-reviewed version, permitted age window and current proof assigned to that version, and screened lineage. No universal age in application code. Unknown lineage is not a positive result. Consent to introductions is not authorization to breed. Never expose a medical suitability score. No billing input.

### Billing state machine

Intent snapshots SKU, XTR amount, duration, payer and nonce. Only a matching unexpired pre-checkout can be approved. Telegram limits the response to ten seconds. Use a smaller internal timeout. A confirmed successful_payment can credit once, never a UI callback. A refund is terminal for its charge even if it arrives first. Unknown payloads or conflicts need reconciliation. Preserve original charge and distinct refund records. Prepare → independently approve → submit once → confirmed or uncertain. Uncertain network results require receipt review before a new attempt. Manual 30-day term, no automatic debits. Support, cancellation and refund status must remain accessible after expiry. Physical goods and donations are out of scope.

### Release review

First validate real PostgreSQL and the browser with isolated synthetic identities. Record exact SHA, workflow URL, counts, screenshots, provider scope and blockers. Local-only data never becomes production supply. Review the candidate with the owner before fast-forwarding main. No deployment, external messaging or live payment testing without separate permission.
