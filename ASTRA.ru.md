# Handoff для Astra 6.3
## Входной промпт
Твоя задача — разработать Zooffer с нового листа на основе этого репозитория исследований. НЕ подтягивай v1/v2 архивы и не переносить прежний UI, жёлто-лиловую палитру или legacy. Уровень — коммерческая социальная платформа владельцев животных (ориентир GAVS по качеству, не копирование дизайна/исходников), с основным сценарием ответственного подбора пары для собак и кошек. Прочитай 4 документа полностью. Раздели проверенные данные, гипотезы, operator prerequisites. Если нужна альтернатива стека, обоснуй ADR. Реши UI через 3 целостных palette mockups (выбрать одну с владельцем), собственный логотип и UI kit до массового кодирования. Не подменяй продукт демо; не заявляй готовый неработающий API, оплату и инфраструктуру. Не создавай фейковые отзывы, реальные аккаунты, не отправляй внешние сообщения, не покупай и не публикуй реальный контент без разрешения.
## Порядок
0. Verify references current; resolve all high-risk unknowns and separate operator decisions. Create technical design and ADR (data map, API contract, role matrix, versioned welfare policies, payment/refund machine, threat model, UI reference screenshots of original mockups). Send design variants for review, independently continue architecture. 
1. Bootstrap repo, strict typed/lint/test, CI with real PG, local dev environment clean one command, health/readiness, migrations, no production seeds. Both READMEs EN primary + RU. 
2. Authentication, privacy/data/export/delete, pet profiles, quarantine media, typed breed data, staff RBAC/MFA, admin audit. Vertical slice tested through actual web/Mini App simulation. 
3. Safe discovery with explicit owner consent and configurable expert-approved rule sets, mutual match state machine, real-time/poll chat, block/reports, atomic DB. No owner contacts before authorized scope. 
4. Content: home/feed, posts/comments/reactions, city/breed groups, local map with provider adapter, walks and lost flow (privacy-first), notification prefs and accessible UX. 
5. Verified provider directory and requests; P1 shelters/catalog/story/doc vault; do not make commerce active until gates. 
6. Stars digital subscriptions, ledger idempotency, refund reconciliation and support, cancellation UX; implement mocked and staged test harness; don't claim actual success without controlled real checkout/refund.
7. Original production-level design system, responsive screen evidence every route, AA, keyboard/mobile reduced motion, public SEO and private noindex+auth, bilingual copy. 
8. E2E browser actual API+DB, unit/integration/safety/payment concurrency and negative tests, dependency audit, nonroot compose health+real recovery, deploy docs, launch checklist and ops. 
9. Before main: candidate branch, review with screenshots, verify workflows on exact tree; merge fast-forward (no history rewrite), verify main. 
## Mandatory acceptance matrix
- A01 account and identity: invalid/expired/replayed Telegram data rejected, account linking consensual; two distinct real DB accounts verified.
- A02 CRUD/ownership: pet and posts persist, private images and docs denied to another account; delete/export actually checked.
- A03 matching: eligibility gates reject disallowed or unverified cases; concurrent likes yield one match; chat without match denied; blocking immediate.
- A04 social: post/comment/reaction/group and scope, pending content not visible; report resolved by MFA moderator with audit, delete/timestamps.
- A05 map/lost: real map adapter + fallback; GPS denial safe; coarse public and private sighting; expire visibility, localized alerts and closure; no public exact user coordinates.
- A06 services/events: moderated profile, request and state updates, booking/RSVP concurrency, no fake ratings. Marketplace P1 catalogue separately gated.
- A07 billing: verified invoice snapshot, valid webhook, pre-checkout deadline, payer/currency/amount, duplicate/refund-first/unknown refunds; entitlement server derived, accessible cancellation/help. Real controlled transaction only with approval; until then label not live verified.
- A08 UX: all 320/390/768/1440 route screenshots, no clipping, blank or dead controls, proper loading/empty/error, screen reader, focus, keyboard/safe area, RU/EN.
- A09 security: IDOR matrix full, CSRF/XSS/SSRF/upload limits, staff MFA, rate controls, secrets and audit; no critical unmitigated CVEs.
- A10 deployment: compose env validation, domain/TLS, nonroot, migrations/backups restore, observability, legal/consent gates. Working local staging without fake providers advertised as real.
- A11 commercial readiness: approved operator policies, vet-reviewed rule sets, live provider accounts/test permissions, moderation staffing, business plan and metrics; no guarantee income.
## Deliver report
For each milestone give SHA, workflow URL, commands, test counts+skips, actual UI screenshot (not mockup), verified live dependencies versus simulation, remaining blockers and owner action, no embellishment. Keep README bilingual and honest. Final docs must include install/deploy, configuration, backup/restore, incident response, support/refund, architecture, safety, privacy, accessibility, marketing and feature maturity. 
## User decisions to request before irreversible launch 
Design selection (not old yellow/lilac). Operator/domain/jurisdiction, city, age/certification policy and vetted breed-specific rules, moderator staffing, approved hosting and map data contract, Telegram bot and SKU price/renewal/refund terms, scope of real payment test, budget and outreach. No effect on production until user approves. Default production registration and breeding disabled until these reviewed; don't call feature flags permanent demo mode—operator can safely enable under checklist. 
