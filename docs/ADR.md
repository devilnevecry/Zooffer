# 0001 · Candidate architecture

Owner selected B on the original [boards](design/boards.png). [Component reference](design/kit.png) uses the shipped Manrope fonts (OFL) and semantic variables. Accent #245bb3, paired-loop heart, editorial vector rather than unlicensed pet portraits. 8px rhythm, 12px controls, 44px minimum actions, keyboard focus and reduced motion. A design reference is not acceptance evidence.

## Decisions

One same-origin process. Python 3.12 FastAPI and psycopg 3, SQL migrations and explicit row locks rather than an ORM to make permission predicates, concurrency and constraints inspectable. React + Vite strict TS client, generated OpenAPI types. FastAPI renders indexable public HTML and metadata for a finite route set instead of running a second Node SSR server. Static app assets carry no private state. Authenticated endpoints require a hashed session. Pilot operates in one configured city with a closed area vocabulary, so no PostGIS, continuous GPS or external geocoder. Leaflet may fetch only approved tiles, list works independently. Encrypted small image objects in Postgres keep access, removal and backup transactional. Move to private object storage with retention parity before scale. Polling and durable in-app notifications avoid an additional broker. No push delivery promise.

## Roles and data map

|Principal|Access|Never inferred from|
|---|---|---|
|Visitor|public informational pages, onboarding|cookie presence alone|
|Owner 18+|own identity, preferences, pets, export/delete, private uploads, reports|public handle, email|
|Other owner|approved area content, group content within membership, sanitized candidates, mutual chat, own RSVPs and requests|knowing a UUID|
|Provider / shelter|approved listing and incoming requests|payment|
|Moderator|MFA, queued material with reason, reports, proof decisions, recorded actions|a client role flag|
|Support|billing exceptions, restricted case work|moderation permission|
|Operator|offline migrations, vetted rules, role provisioning, keys and restore|a web registration|

Private identifiers: Telegram subject, login hash, age declaration, consent version, session digest, reviewer OTP, evidence, private sightings. Do not log bodies, session or location. Public projections exclude owner identifiers, exact birth, private media, and evidence. In-app posts and events require review. Publication does not imply medical certification. Keep message access limited to current participants. On withdrawal revoke votes and active conversations. Erase account-linked records via FK cascades. Audit and financial retention need a separate lawful schedule before activation.

## Protocol and threats

JSON /api/v1, cookie HttpOnly, SameSite, exact Origin and non-simple request header on mutations. Independent secret-authenticated webhook. Enforce bounds before decode. Never fetch submitted URLs. SQL parameters, render escaped text, no inline script. 401 for session, 403 for scope, 404 hidden, 409 transition, 422 input, 429 throttle. OpenAPI is the field-level contract. Require separate IDOR tests per object, signature/replay tests, moderator step-up, content isolation, capacity races and recovery. Residual risks include dishonest attestations, text obfuscation, abusive staff, compromised host, tile vendor correlation, weak passwords and distributed abuse.

Pair key = sorted pet UUIDs + goal. Serialize both pets, verify consent, unique pair and reciprocal votes. Breeding additionally needs reviewed species/breed policy revision with validity, reviewed evidence bound to revision, age bounds, intact status, known independent lineage, opposite sex. Missing, withdrawn or expired means deny including existing chat. No thresholds supplied by developers for production. No premium override.

Manual 30-day XTR intent (snapshot, nonce, payer) → time-bounded pre-check → confirmed receipt → access until expiry or refund. Unique update and charge, refund tombstone wins regardless of ordering. Unknowns stay for reconciliation. No automatic renewal, retry of uncertain refund, or active sales until API, legal and operator clearance.

## Evidence boundary

All 35 public references from the research returned proxy 403 on this machine (see references.txt, repeat with python scripts/references.py). No current claims about partners, prices, law, veterinary criteria, Stars or vendor terms verified. Dates in research are source labels. Conversion, liquidity, cost and reward forecasts are hypotheses. Validate official docs, RU residency and processor rules, registry policy, support and refund SLA before any pilot. No archived code used.
